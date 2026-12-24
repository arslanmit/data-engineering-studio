"""Run the warehouse project without containers, or replay what the evidence has recorded."""

import atexit
import base64
import functools
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.workspace_support import DONE, ROOT, message, output, removed
from warehouse import acceptance
from warehouse.lab import SURPRISES
from workspace_runner import container
from workspace_runner.manifest import canonical

needs_dbt = unittest.skipUnless(os.environ.get("STUDIO_TEST_DBT") == "1", "Set STUDIO_TEST_DBT=1 to run dbt with uv")


def pinned(runtime):
    """Stand in for container.pin. These tests do not need the image."""
    return runtime.image, runtime.image if "@" in runtime.image else f"{runtime.image}@sha256:{'0' * 64}"


@functools.cache
def dbt_python():
    """Let uv install what the image holds, from the same lock file. Return the Python that can import it.

    Call this once before several threads need it. The cache does not make them wait for each other.
    """
    folder = tempfile.mkdtemp(prefix="studio-dbt-")
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    subprocess.run(["uv", "venv", "--quiet", "--python", "3.12", folder], check=True)
    python = f"{folder}/bin/python"
    subprocess.run(["uv", "pip", "install", "--quiet", "--python", python, "--require-hashes", "--requirement",
                    str(acceptance.LOCK)], check=True)
    return python


def local(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for container.run with a local process. The guest program is the real one."""
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder).resolve() / "project"
        source = container.GUEST.replace('Path("/tmp/project")', f"Path({str(target)!r})")
        assert source != container.GUEST
        result = subprocess.run([dbt_python(), "-I", "-B", "-u", "-c", source], input=payload, capture_output=True,
                                timeout=limits["timeout_seconds"] + 5)
    for line in result.stdout.splitlines():
        on_line(line)
    return container.Outcome("exited", result.returncode, log=result.stderr.decode()[-container.MAX_LOG:])


def recorded(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for container.run by sending the recorded rows of the same choice. Edited files make no difference."""
    evidence = acceptance.unpack(json.loads((ROOT / "docs/evidence/warehouse.json").read_text()))
    settings = json.loads(payload)["parameters"]
    design = next(design for design in evidence["designs"]
                  if all(settings[name] == value for name, value in design["request"].items() if name != "mode"))
    case = acceptance.CASES.index({name: settings[name] for name in SURPRISES})
    steps = [0, 1, 2 + 2 * case, 3 + 2 * case]
    builds = [{**design["builds"][step], "step": number} for number, step in enumerate(steps, 1)]
    states = [{"step": number, "table": name, "row": row} for number, step in enumerate(steps, 1)
              for name, rows in design["tables"][step].items() for row in rows]
    packages = design["attempt"]["manifest"]["dependencies"]["packages"]
    for line in (message(op="runtime", python="3.12.0", machine="test", packages=packages),
                 *output("builds/part-00000.jsonl", builds), *output("states/part-00000.jsonl", states), DONE):
        on_line(line)
    return container.Outcome("exited", 0)


def project_of(payload):
    """Decode the files that a runner receives."""
    return {name: base64.b64decode(body) for name, body in json.loads(payload)["files"].items()}


def file_of(rows):
    return "".join(canonical(row) + "\n" for row in rows).encode()


class LocalCase(unittest.TestCase):
    """Never ask Docker about images and containers that these tests do not have."""

    def setUp(self):
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.enterContext(patch("workspace_runner.container.pin", pinned))

    def record(self, plan, files=None):
        """Perform a part of the acceptance plan, optionally with other project files."""
        with tempfile.TemporaryDirectory() as root:
            return acceptance.unpack(acceptance.record(root, local, plan, files))
