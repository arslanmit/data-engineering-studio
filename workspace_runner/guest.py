"""Run one project inside a disposable container.

The host sends this file as the program and the project as JSON on standard input. Rows travel
back over the original standard output as they are written. Prints go to standard error.
"""

import base64
import hashlib
import json
import os
import platform
import runpy
import signal
import sys
import types
from importlib import metadata
from pathlib import Path

ROOT = Path("/tmp/project")


def supervise(seconds):
    """Continue in a child process, so that nothing the program does can stop its deadline.

    The host normally ends a late run. This matters when the host process is gone.
    """
    child = os.fork()
    if child == 0:
        return

    def expire(*_):
        os.kill(child, signal.SIGKILL)
        os._exit(124)

    signal.signal(signal.SIGALRM, expire)
    signal.alarm(seconds)
    code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
    os._exit(code if code >= 0 else 128 - code)


def main():
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)

    def emit(op, **fields):
        channel.write(json.dumps({"op": op, **fields}, separators=(",", ":")) + "\n")
        channel.flush()

    envelope = json.load(sys.stdin)
    supervise(envelope["seconds"])
    for path, body in envelope["files"].items():
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(body))
    emit("runtime", python=platform.python_version(), machine=platform.machine(),
         packages={d.metadata["Name"]: d.version for d in metadata.distributions()})

    def write_rows(path, rows):
        """Stream dictionaries to one JSONL output file and return the row count."""
        emit("begin", path=path)
        checksum, count = hashlib.sha256(), 0
        for row in rows:
            # JSON turns every key into text. Convert first so that both sides sort the same keys.
            row = json.loads(json.dumps(row, allow_nan=False))
            line = json.dumps(row, sort_keys=True, separators=(",", ":"))
            checksum.update(line.encode("ascii") + b"\n")
            emit("row", path=path, row=row)
            count += 1
        emit("end", path=path, rows=count, sha256="sha256:" + checksum.hexdigest())
        return count

    def read_rows(path):
        with (ROOT / path).open(encoding="utf-8") as lines:
            return [json.loads(line) for line in lines if line.strip()]

    module = types.ModuleType("workspace_io")
    module.parameters, module.seed = envelope["parameters"], envelope["seed"]
    module.read_rows, module.write_rows = read_rows, write_rows
    sys.modules["workspace_io"] = module
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    try:
        runpy.run_path("main.py", run_name="__main__")
    except SystemExit as stop:
        if stop.code not in (None, 0):
            raise
    emit("done")


main()
