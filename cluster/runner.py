"""Perform one run: open a cluster, play a story in it, remove the cluster, and hand the rows to the workspace.

The workspace knows runs in one container. This runner speaks the same language, so manifests, snapshots, cancellation and
recovery stay as they are. The program of the project runs inside the cluster and never on the host.
"""

import base64
import json
import time
from pathlib import Path

from cluster.machine import BUILD, DESK_MB, NODE, NODE_MB, PAUSE, TOOLS, WORKER, Broken, Machine, Stopped, docker, sweep
from cluster.story import Story
from workspace_runner.container import MAX_LOG, Outcome
from workspace_runner.manifest import digest

# The worker gets these limits from main.tf and from the cluster. One step of a story may take the time.
LIMITS = {"memory_mb": 64, "cpu_percent": 50, "pids": 64, "timeout_seconds": 100}
WHOLE_SECONDS = 840  # A little less than the lifetime of a cluster.
LOCK = (Path(__file__).parent / "images/tools/.terraform.lock.hcl").read_bytes()


def images():
    """Return the ID of the tools, if this computer has all images. The pinned ones say by themselves what they are."""
    from lakehouse.runner.server import require_local_docker

    require_local_docker()
    for image, way in ((TOOLS, BUILD), *((image, f"docker pull {image}") for image in (NODE, PAUSE, WORKER))):
        try:
            found = docker("image", "inspect", "--format", "{{.Id}}", image, timeout=20).strip()
        except (Broken, OSError):
            raise ValueError(f"Docker is not running, or an image is missing. Get it with: {way}") from None
        if image == TOOLS:
            tools = found
    return tools


def remove(store_id, run_ids):
    return sweep(store_id, set(run_ids))


def run(store_id, run_id, payload, limits, cancel, on_line):
    """Play the story that the parameters name. Return the outcome as the workspace expects it from a container."""
    envelope = json.loads(payload)
    files = {name: base64.b64decode(body) for name, body in envelope["files"].items()}
    deadline = time.monotonic() + WHOLE_SECONDS

    def stop():
        if cancel.is_set():
            raise Stopped("cancelled")
        if time.monotonic() > deadline:
            raise Stopped("timed_out")

    def send(op, **fields):
        on_line(json.dumps({"op": op, **fields}).encode())

    def masked(text):
        """Take every password and token out of a text. A changed project may print one, or write it into a name."""
        for word in story.secret if story else ():
            text = text.replace(word, "(secret)")
        return text

    def begin(path):
        send("begin", path=path)
        sent[path] = []

    def add(path, row):
        sent[path].append(row := json.loads(masked(json.dumps(row))))
        send("row", path=path, row=row)

    def finish(path):
        lines = "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in sent[path])
        send("end", path=path, rows=len(sent[path]), sha256=digest(lines.encode("ascii")))

    try:
        if {**limits, "timeout_seconds": None} != {**LIMITS, "timeout_seconds": None}:
            raise ValueError("Only timeout_seconds can change here. The other limits of the worker stand in rewards/main.tf.")
        tools = images()
        stop()
    except Stopped as error:
        return Outcome(str(error))
    except (ValueError, OSError) as error:
        return Outcome("rejected", error=error if isinstance(error, ValueError) else ValueError("Docker is not running."))
    machine, story, spoken, sent, outcome = Machine(store_id, run_id, stop=stop), None, [], {}, None
    try:
        machine.open()
        about = machine.ask("about")
        send("runtime", **{name: about[name] for name in ("python", "machine", "packages")})
        path = "steps/part-00000.jsonl"
        begin(path)
        story = Story(machine, files, LOCK, envelope["parameters"], limits["timeout_seconds"],
                      tell=lambda step: add(path, step), spoken=spoken)
        story.play()
        finish(path)
        version = machine.api("GET", "/version")["body"]["gitVersion"]
    except Stopped as error:
        outcome = Outcome(str(error))
    except Broken as error:
        spoken.append(f"\n{error}\n")
        outcome = Outcome("exited", 1)  # The story could not go on. The log says why.
    except (LookupError, TypeError, AttributeError) as error:
        spoken.append(f"\nThe story cannot use the changed project. {type(error).__name__}: {error}\n")
        outcome = Outcome("exited", 1)
    except (ValueError, OSError) as error:
        outcome = Outcome("rejected", error=error)
    finally:
        try:
            left = machine.close()
        except (Broken, OSError) as error:  # Docker cannot say what is left, so nobody may claim that nothing is.
            spoken.append(f"\n{error}\n")
            left, outcome = {"containers": 1, "networks": 1, "volumes": 1}, outcome or Outcome("exited", 1)
    log = masked("".join(spoken))[-MAX_LOG:]
    removed = not any(left[name] for name in ("containers", "networks", "volumes"))
    if outcome is None:
        try:
            tables = {**story.rows, "cluster": [{
                "kubernetes": version, "terraform": about["terraform"], "provider": about["provider"], "node": NODE, "worker": WORKER, "pause": PAUSE,
                "tools": f"{TOOLS}@{tools}", "node_mb": NODE_MB, "desk_mb": DESK_MB, "left": left}]}
            for path, rows in ((f"{name}/part-00000.jsonl", rows) for name, rows in tables.items() if name != "steps" and rows):
                begin(path)
                for row in rows:
                    add(path, row)
                finish(path)
            send("done")
            outcome = Outcome("exited", 0)
        except (ValueError, OSError) as error:
            outcome = Outcome("rejected", error=error)
    outcome.log, outcome.removed = log, removed
    return outcome
