"""Share scripted guests and a stand-in Docker client between the workspace tests."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from workspace_runner import container, runs
from workspace_runner.lab import fixture_files
from workspace_runner.manifest import canonical, digest
from workspace_runner.store import Workspace

ROOT = Path(__file__).resolve().parents[1]
# Wider text also stands in for system fonts that are wider than the one on this machine.
WIDE_TEXT = "*{letter-spacing:.12em!important;word-spacing:.16em!important}"
ROWS = [{"event_id": "A", "player": 7, "points": 8}, {"event_id": "B", "player": 7, "points": 8}]
FAKE_DOCKER = """
import json, os, sys, time
from pathlib import Path

state = Path(os.environ["FAKE_DOCKER"])
plan = json.loads((state / "plan.json").read_text())
created, command = state / "created", sys.argv[1]
if os.getsid(0) == os.getpid():
    (state / f"session-{command}").touch()
while (state / f"hold-{command}").exists():
    time.sleep(0.02)
if command == "context":
    print("unix:///fake.sock")
elif command == "create":
    if "create_error" in plan:
        sys.exit(plan["create_error"])
    (state / "arguments.json").write_text(json.dumps(sys.argv[2:]))
    created.write_text(next(a for a in sys.argv if a.startswith("studio.workspace.run=")).partition("=")[2])
elif command == "ps":
    if created.exists():
        print("container", created.read_text())
elif command == "rm":
    created.unlink()
elif command == "inspect":
    print(plan.get("state", f"exited {plan.get('exit_code', 0)}"))
elif command == "start":
    (state / "payload.json").write_bytes(sys.stdin.buffer.read())
    sys.stderr.write(plan.get("log", ""))
    sys.stderr.flush()
    for line in plan["lines"]:
        if len(line) > 8192:
            # Pipes deliver long lines in pieces of any size.
            sys.stdout.write(line[:100])
            sys.stdout.flush()
            time.sleep(0.2)
            line = line[100:]
        print(line, flush=True)
    while plan.get("endless"):
        sys.stdout.write("x" * 8192)
    os.close(1), os.close(2)
    time.sleep(plan.get("linger_seconds", 0))
    os._exit(plan.get("exit_code", 0))
"""


def wait_for(condition, seconds=20):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("The expected state was never reached.")
        time.sleep(0.02)


def message(**fields):
    return json.dumps(fields, separators=(",", ":")).encode()


RUNTIME = message(op="runtime", python="3.12.0", machine="test", packages={})
DONE = message(op="done")


def output(path="awards/part-00000.jsonl", rows=ROWS):
    body = "".join(canonical(row) + "\n" for row in rows).encode()
    return [message(op="begin", path=path), *(message(op="row", path=path, row=row) for row in rows),
            message(op="end", path=path, rows=len(rows), sha256=digest(body))]


def complete(**options):
    return [RUNTIME, *output(**options), DONE]


def removed(store_id, run_ids):
    """Stand in for container.remove when every container was found and removed."""
    return set(run_ids)


def guest(lines=None, outcome=None):
    """Imitate container.run without Docker, honouring cancellation between lines."""
    def run(store_id, run_id, payload, limits, cancel, on_line):
        for line in complete() if lines is None else lines:
            if cancel.is_set():
                return container.Outcome("cancelled")
            on_line(line)
        return outcome or container.Outcome("cancelled" if cancel.is_set() else "exited", 0)
    return run


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.workspace = Workspace(self.root)
        self.project = self.workspace.create("project-a", fixture_files())
        self.enterContext(patch("workspace_runner.container.remove", removed))

    def run_guest(self, *arguments, **options):
        return runs.execute(self.project, runner=guest(*arguments), **options)

    def leftovers(self):
        return list((self.project.path / "staging").iterdir())

    def crash(self, statement, project="project-a", root=None):
        """Exit a separate host process without any cleanup at the patched step."""
        program = textwrap.dedent("""
            import os
            from unittest.mock import patch
            from tests.workspace_support import guest
            from workspace_runner import runs, store
            stop = lambda *a, **k: os._exit(9)
            project = store.Workspace({root!r}).project({project!r})
        """).format(root=str(root or self.root), project=project) + textwrap.dedent(statement)
        self.assertEqual(subprocess.run([sys.executable, "-c", program], cwd=ROOT).returncode, 9)

    def crash_before_commit(self, **options):
        self.crash("""
            with patch.object(store.Project, "_commit", stop):
                runs.execute(project, runner=guest())
        """, **options)


class FakeDocker:
    """Put a scripted client first on PATH and expose what the runner sent to it."""

    def __init__(self, case, lines=None, **plan):
        self.state = Path(case.enterContext(tempfile.TemporaryDirectory()))
        program, script = self.state / "docker.py", self.state / "docker"
        program.write_text(FAKE_DOCKER)
        # A shell wrapper allows spaces in the interpreter path, which a shebang line does not.
        script.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -I {shlex.quote(str(program))} "$@"\n')
        script.chmod(0o755)
        lines = complete() if lines is None else lines
        (self.state / "plan.json").write_text(json.dumps({"lines": [line.decode() for line in lines], **plan}))
        self.environment = {**os.environ, "PATH": f"{self.state}{os.pathsep}{os.environ['PATH']}",
                            "FAKE_DOCKER": str(self.state)}
        self.environment.pop("DOCKER_HOST", None)
        self.environment.pop("DOCKER_CONTEXT", None)
        case.enterContext(patch.dict(os.environ, self.environment, clear=True))
        case.assertEqual(shutil.which("docker"), str(script))

    def hold(self, command):
        """Make one client command wait until release(), as a slow or hung engine would."""
        (self.state / f"hold-{command}").touch()
        return self

    def release(self, command):
        (self.state / f"hold-{command}").unlink()

    def started(self, command):
        return (self.state / f"session-{command}").exists()

    @property
    def container_exists(self):
        return (self.state / "created").exists()

    def arguments(self):
        return json.loads((self.state / "arguments.json").read_text())

    def payload(self):
        return json.loads((self.state / "payload.json").read_text())
