"""Execute one project version and publish its output only when the run completes."""

import base64
import contextlib
import functools
import json
import os
import signal
import subprocess
from pathlib import Path

from workspace_runner import container
from workspace_runner.manifest import (
    MANIFEST_VERSION, canonical, check_names, digest, files_digest, new_run_id, rows_digest, safe_path, utc_now,
)
from workspace_runner.store import settings, source_digests, write_tree

REPOSITORY = Path(__file__).resolve().parents[1]
MAX_OUTPUT_BYTES = 1_048_576
MAX_OUTPUT_ROWS = 10_000
MAX_OUTPUT_FILES = 32
ENGINE_FAILED = "Docker could not complete the run. Check the engine, the pinned Python image and the program log."
# Read when this module loads, so an edit on disk cannot change how a running process describes itself.
RUNNER_DIGEST = files_digest({
    **{path.name: digest(path.read_bytes()) for path in Path(__file__).parent.glob("[!.]*.py")},
    "guest.py": digest(container.GUEST.encode("utf-8")),
})


class Cancellation:
    """A flag that a signal handler can set. An Event takes a lock, which could deadlock there.

    The run answers with a flag of its own. While it is unsettled, it may own a container or an open record.
    """

    def __init__(self):
        self.requested = self.unsettled = False

    def set(self):
        self.requested = True

    def is_set(self):
        return self.requested


class LimitExceeded(ValueError):
    """The program wrote more than one run may hold."""


def on_stop(action):
    """Call action(number) for each stop signal. Keep one that is already ignored, as nohup does for SIGHUP.

    The action must only set a flag. A closing terminal sends two signals, and an exception raised for the
    second one would interrupt the cleanup.
    """
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(number) != signal.SIG_IGN:
            signal.signal(number, lambda received, _: action(received))


def announce(text, stream):
    """Print optional text. A closed terminal must not fail a run."""
    try:
        print(text, file=stream, flush=True)
    except OSError:
        # Discard the rest, including text that Python would otherwise flush again on exit.
        with open(os.devnull, "wb") as nowhere:
            os.dup2(nowhere.fileno(), stream.fileno())


@functools.cache
def identity():
    """Describe the loaded runner once. The digest identifies it even in a changed checkout."""
    def git(*arguments):
        return subprocess.check_output(["git", "-C", str(REPOSITORY), *arguments],
                                       text=True, timeout=10, stderr=subprocess.DEVNULL).strip()
    try:
        revision, dirty = git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))
    except (OSError, subprocess.SubprocessError):
        revision = dirty = None
    return {"revision": revision, "dirty": dirty, "runner_digest": RUNNER_DIGEST}


class Collector:
    """Turn guest messages into staged files. The guest is never trusted with a path or a digest."""

    def __init__(self, base, observer):
        self.base, self.observer = base, observer
        self.files, self.datasets, self.runtime = {}, {}, None
        self.handle = self.name = None
        self.bytes = self.rows = self.count = 0
        self.done = False
        base.mkdir()

    def __call__(self, line):
        try:
            message = json.loads(line)
            operation = message.pop("op")
            if self.done or (self.runtime is None) != (operation == "runtime"):
                raise ValueError("The messages are out of order.")
            {"runtime": self._runtime, "begin": self._begin, "row": self._row,
             "end": self._end, "done": self._done}[operation](**message)
        except LimitExceeded:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
            raise ValueError(f"Invalid output message. {error}") from None
        if operation != "runtime":
            self.observer({"open_file": self.name if self.handle else None,
                           "complete_files": len(self.files), "staged_rows": self.rows})

    def _runtime(self, python, machine, packages):
        self.runtime = {"python": python, "machine": machine, "packages": packages}

    def _begin(self, path):
        parts = safe_path(path)
        if len(parts) < 2 or not path.endswith(".jsonl"):
            raise ValueError("Write to <dataset>/<name>.jsonl.")
        if self.handle or path in self.files:
            raise ValueError("Write each file once, one after another.")
        if len(self.files) >= MAX_OUTPUT_FILES:
            raise LimitExceeded(f"A run may write at most {MAX_OUTPUT_FILES} files.")
        check_names([*self.files, path])
        target = self.base / path
        target.parent.mkdir(parents=True, exist_ok=True)
        self.handle, self.name, self.count = target.open("xb"), path, 0

    def _row(self, path, row):
        if self.handle is None or path != self.name or not isinstance(row, dict):
            raise ValueError("Write objects to the open file.")
        body = canonical(row).encode("ascii") + b"\n"
        self.bytes += len(body)
        self.rows += 1
        self.count += 1
        if len(body) > container.MAX_ROW:
            raise LimitExceeded(container.ROW_TOO_LARGE)
        if self.bytes > MAX_OUTPUT_BYTES or self.rows > MAX_OUTPUT_ROWS:
            raise LimitExceeded(f"A run may write at most {MAX_OUTPUT_ROWS} rows and {MAX_OUTPUT_BYTES} bytes.")
        self.handle.write(body)
        self.handle.flush()
        self.datasets.setdefault(path.rpartition("/")[0], []).append(row)

    def _end(self, path, rows, sha256):
        if self.handle is None or path != self.name:
            raise ValueError("Close the open file.")
        os.fsync(self.handle.fileno())
        self.close()
        actual = digest((self.base / path).read_bytes())
        if (rows, sha256) != (self.count, actual):
            raise ValueError("The guest and host disagree about the file contents.")
        self.files[path] = {"sha256": actual, "rows": self.count}

    def _done(self):
        if self.handle or not self.files:
            raise ValueError("Close at least one output file before finishing.")
        self.done = True

    def close(self):
        handle, self.handle = self.handle, None
        if handle:
            # On a full disk, closing writes the buffered row again and fails again. _end() checks complete files.
            with contextlib.suppress(OSError):
                handle.close()


def _failure(error):
    # An OSError can name a host path, so keep its text out of the durable record.
    return str(error)[:200] if isinstance(error, ValueError) else "Workspace storage failed."


def _judge(outcome, collector, cancel):
    """Return (status, reason) for a finished container. Only a complete run may succeed."""
    if outcome.reason in ("cancelled", "timed_out"):
        return outcome.reason, None
    if outcome.reason == "rejected":
        if not isinstance(outcome.error, (ValueError, OSError)):
            raise outcome.error
        return "failed", _failure(outcome.error)
    if cancel.is_set():
        return "cancelled", None
    if outcome.reason == "unavailable":
        return "failed", ENGINE_FAILED
    if outcome.exit_code == 137:
        return "failed", "The container was killed. Check its memory limit."
    if outcome.exit_code != 0:
        return "failed", f"The program exited with status {outcome.exit_code}."
    if not collector.done:
        return "failed", "The program ended before finishing its output."
    return "succeeded", None


def execute(project, *, cancel=None, observer=lambda progress: None, runner=None):
    """Run the working files in the image that they need. Return the recorded attempt plus captured diagnostics.

    The observer receives progress after each accepted message. An error it raises ends the run.
    """
    cancel = cancel or Cancellation()
    with project.lock():
        project.recover_locked(container.remove)
        files = project.files()
        if "main.py" not in files:
            raise ValueError("Add main.py to the project.")
        parameters, seed = settings(files)
        data, code = source_digests(files)
        runtime = container.choose_runtime(files)
        image, image_name = container.pin(runtime)
        runner = runner or functools.partial(container.run, isolation=runtime.isolation, image=image)
        run_id, limits = new_run_id(), project.limits
        manifest = {
            "manifest_version": MANIFEST_VERSION, "project_id": project.id, "run_id": run_id,
            "status": "running", "seed": seed, "parameters": parameters, "limits": limits,
            "code": {**identity(), "digest": code},
            "input": {"digest": files_digest(data), "files": data},
            "dependencies": {"image": image_name, "python": None, "machine": None, "packages": {}},
            "timestamps": {"created": utc_now(), "started": None, "finished": None}, "output": None,
        }
        # Set this before looking at the request. Whoever cancels does the opposite, so one of the two always notices.
        cancel.unsettled = True
        try:
            return _attempt(project, manifest, files, cancel, observer, runner)
        finally:
            cancel.unsettled = False


def _attempt(project, manifest, files, cancel, observer, runner):
    """Run a prepared manifest in a container and settle it, whatever happens."""
    if cancel.is_set():
        return {**_settle(project, manifest, None, "cancelled", None, True), "log": ""}
    run_id, limits = manifest["run_id"], manifest["limits"]
    project.record(manifest)
    log, collector, removed = "", None, None
    try:
        staging = project.staging(run_id)
        staging.mkdir()
        write_tree(staging / "source", files)
        collector = Collector(staging / "output", observer)
        manifest["timestamps"]["started"] = utc_now()
        project.record(manifest)
        payload = json.dumps({
            "files": {name: base64.b64encode(body).decode("ascii") for name, body in files.items()},
            "parameters": manifest["parameters"], "seed": manifest["seed"], "seconds": limits["timeout_seconds"] + 10,
        }).encode("ascii")
        outcome = runner(project.workspace.id, run_id, payload, limits, cancel, collector)
        log, removed = outcome.log, outcome.removed
        manifest["dependencies"].update(collector.runtime or {})
        status, reason = _judge(outcome, collector, cancel)
        if status == "succeeded":
            finished = {**manifest, "status": status,
                        "timestamps": {**manifest["timestamps"], "finished": utc_now()},
                        "output": {"digest": rows_digest(collector.datasets), "files": collector.files}}
            project.publish(finished)
    except (ValueError, OSError) as error:
        status, reason = "failed", _failure(error)
    except BaseException:
        _settle(project, manifest, collector, "interrupted", "The host stopped the run.", removed)
        raise
    return {**_settle(project, manifest, collector, status, reason, removed), "log": log}


def _settle(project, manifest, collector, status, reason, removed):
    """Close, clean and record an attempt whatever its outcome."""
    if collector:
        collector.close()
    run_id = manifest["run_id"]
    if removed is None:
        removed = container.remove(project.workspace.id, [run_id]) is not None
    if project.is_current(run_id):
        manifest, reason = project.snapshot(run_id)[0], None
    else:
        project.discard(run_id)
        manifest = {**manifest, "status": status, "timestamps": {**manifest["timestamps"], "finished": utc_now()}}
    cleanup = {"container_removed": removed, "staging_removed": not project.staging(run_id).exists()}
    project.record(manifest, reason=reason, cleanup=cleanup)
    return {"manifest": manifest, "reason": reason, "cleanup": cleanup}
