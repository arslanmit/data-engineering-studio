"""Own one container from creation to verified removal, with a deadline and cancellation."""

import os
import selectors
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from web.script_runner import IMAGE

# Read once, so a long-running server executes the same guest that its manifests describe.
GUEST = Path(__file__).with_name("guest.py").read_text(encoding="utf-8")


def isolate(shared_memory=("--ipc=none",), scratch="16m"):
    return (
        "--network=none", *shared_memory, "--read-only", "--cap-drop=ALL",
        "--security-opt", "no-new-privileges=true", "--user", "65534:65534",
        "--tmpfs", f"/tmp:rw,nosuid,nodev,noexec,size={scratch},mode=1777", "--workdir", "/tmp",
        "--ulimit", "nofile=64:64", "--ulimit", "core=0:0", "--log-driver", "none",
    )


@dataclass(frozen=True)
class Runtime:
    """An image, and the restrictions under which its programs can work."""

    image: str
    isolation: tuple
    build: str | None = None  # the command that builds the image, if no registry holds it


ISOLATION = isolate()
DBT = "studio-dbt:1.11.7"
RUNTIMES = {
    "python": Runtime(IMAGE, ISOLATION),
    # dbt needs locks that Python keeps in shared memory. The container gets some that nobody else can see.
    "dbt": Runtime(DBT, isolate(("--ipc=private", "--shm-size=1m"), scratch="64m"),
                   f"docker build --tag {DBT} workspace_runner/images/dbt"),
}
CREATE_SECONDS = 30
MAX_ROW = 65_536
MAX_LINE = MAX_ROW + 1_024  # a row, the name of its file and the message around them
ROW_TOO_LARGE = f"A row may need at most {MAX_ROW} bytes."
MAX_LOG = 8_192
TICK_SECONDS = 0.1
STORE_LABEL = "studio.workspace.store"
RUN_LABEL = "studio.workspace.run"


@dataclass
class Outcome:
    reason: str  # exited, cancelled, timed_out, rejected or unavailable
    exit_code: int | None = None
    log: str = ""  # the end of the program's diagnostics, or the client's message if Docker failed
    removed: bool = True
    error: Exception | None = None  # why the host rejected the output


def _docker(*arguments, timeout):
    """Run one client command in its own session, out of reach of a terminal interrupt."""
    return subprocess.run(["docker", *arguments], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout, check=True, start_new_session=True).stdout


def choose_runtime(files):
    """A project that contains a dbt project needs dbt."""
    return RUNTIMES["dbt" if "dbt_project.yml" in files else "python"]


def pin(runtime):
    """Return the exact image as Docker finds it, and as a manifest names it.

    An image that was built here has no digest from a registry, so its ID takes that place.
    """
    from lakehouse.runner.server import require_local_docker

    if "@sha256:" in runtime.image:
        return runtime.image, runtime.image
    try:
        require_local_docker()
        identity = _docker("image", "inspect", "--format", "{{.Id}}", runtime.image, timeout=20).strip()
    except (OSError, subprocess.SubprocessError):
        raise ValueError(f"Docker is not running, or nobody has built the image {runtime.image} yet. "
                         f"Build it with: {runtime.build}") from None
    return identity, f"{runtime.image}@{identity}"


def containers(store_id, *, running=False):
    """Map each container of one workspace to its run ID, whatever its state, or only those that run now."""
    listed = _docker("ps", "--all", "--no-trunc", "--filter", f"label={STORE_LABEL}={store_id}",
                     *(["--filter", "status=running"] if running else []),
                     "--format", f'{{{{.ID}}}} {{{{.Label "{RUN_LABEL}"}}}}', timeout=20)
    return dict(line.split() for line in listed.splitlines())


def remove(store_id, run_ids):
    """Force removal. Return the runs that still had a container, or None if the engine cannot confirm it."""
    seen = set()
    for _ in range(4):
        try:
            found = {key: run_id for key, run_id in containers(store_id).items() if run_id in run_ids}
            if not found:
                return seen
            seen.update(found.values())
            _docker("rm", "--force", *found, timeout=25)
        except subprocess.TimeoutExpired:
            return None  # An engine that hangs once would hang again.
        except (OSError, subprocess.SubprocessError):
            time.sleep(TICK_SECONDS)
    return None


def run(store_id, run_id, payload, limits, cancel, on_line, *, isolation=ISOLATION, image=IMAGE):
    """Send one payload and pass each complete output line to on_line.

    An exception from on_line ends the run and is returned in the outcome with the program's log.
    """
    from lakehouse.runner.server import require_local_docker

    if cancel.is_set():
        return Outcome("cancelled")  # Stopped while the run was prepared. Nothing was created.
    name, memory = f"studio-workspace-{run_id}", f"{limits['memory_mb']}m"
    try:
        require_local_docker()
        _docker("create", "--name", name, "--label", f"{STORE_LABEL}={store_id}",
                "--label", f"{RUN_LABEL}={run_id}", "--pull=never", "--interactive", *isolation,
                "--pids-limit", str(limits["pids"]), "--memory", memory, "--memory-swap", memory,
                "--cpus", str(limits["cpu_percent"] / 100),
                image, "python", "-I", "-B", "-u", "-c", GUEST, timeout=CREATE_SECONDS)
    except ValueError as error:
        return Outcome("rejected", error=error)  # A remote engine is selected. Nothing was created.
    except subprocess.TimeoutExpired:
        # The engine may still create the container. Leave cleanup pending for the next recovery.
        remove(store_id, [run_id])
        return Outcome("unavailable", log="Docker did not answer in time.\n", removed=False)
    except (OSError, subprocess.SubprocessError) as error:
        log = getattr(error, "stderr", None) or f"{error}\n"
        return Outcome("unavailable", log=log[-MAX_LOG:], removed=remove(store_id, [run_id]) is not None)
    try:
        outcome = _attach(name, payload, limits["timeout_seconds"], cancel, on_line)
    except BaseException:
        remove(store_id, [run_id])
        raise
    outcome.removed = remove(store_id, [run_id]) is not None
    return outcome


def _ended(name):
    """Tell a program error from a refused start or a lost connection, which also make the client fail."""
    try:
        state = _docker("inspect", "--format", "{{.State.Status}} {{.State.ExitCode}}", name, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return "unavailable", None
    status, code = state.split()
    return ("exited", int(code)) if status == "exited" and code != "0" else ("unavailable", None)


def _attach(name, payload, timeout, cancel, on_line):
    log, pending = bytearray(), bytearray()

    def finish(reason, code=None, error=None):
        return Outcome(reason, code, log.decode("utf-8", errors="replace"), error=error)

    with tempfile.TemporaryFile() as stdin:
        stdin.write(payload)
        stdin.seek(0)
        try:
            process = subprocess.Popen(
                ["docker", "start", "--attach", "--interactive", name], stdin=stdin,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        except OSError:
            return finish("unavailable")
        with process:
            deadline = time.monotonic() + timeout
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    selector.register(process.stderr, selectors.EVENT_READ)
                    while selector.get_map():
                        if cancel.is_set():
                            return finish("cancelled")
                        left = deadline - time.monotonic()
                        if left <= 0:
                            return finish("timed_out")
                        for key, _ in selector.select(min(left, TICK_SECONDS)):
                            chunk = os.read(key.fd, 8192)
                            if not chunk:
                                selector.unregister(key.fileobj)
                            elif key.fileobj is process.stderr:
                                # Keep the end, where a traceback names the error.
                                log.extend(chunk)
                                del log[:-MAX_LOG]
                            else:
                                *lines, rest = (pending + chunk).split(b"\n")
                                pending[:] = rest
                                for line in lines:
                                    if cancel.is_set():
                                        return finish("cancelled")
                                    try:
                                        on_line(bytes(line))
                                    except Exception as error:
                                        return finish("rejected", error=error)
                                if len(pending) > MAX_LINE:
                                    return finish("rejected", error=ValueError(ROW_TOO_LARGE))
                while process.poll() is None:
                    # Poll a flag instead of waiting on a lock, which a signal handler could deadlock.
                    if cancel.is_set():
                        return finish("cancelled")
                    if time.monotonic() >= deadline:
                        return finish("timed_out")
                    time.sleep(TICK_SECONDS)
                if process.returncode != 0:
                    return finish(*_ended(name))
                if pending:
                    return finish("rejected", error=ValueError("Output ended in the middle of a row."))
                return finish("exited", 0)
            finally:
                if process.poll() is None:
                    process.kill()
