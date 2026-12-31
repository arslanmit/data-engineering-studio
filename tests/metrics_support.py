"""Run the metrics project without containers and without dbt."""

import base64
import functools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from metrics import acceptance
from metrics.lab import SUPERVISOR, SURPRISES
from tests.warehouse_support import pinned
from tests.workspace_support import DONE, ROOT, message, output, removed
from workspace_runner import container

# The supervisor of the warehouse stage imports dbt. These modules hold the names that it wants, and nothing behind them.
NO_DBT = f"""import sys, types
sys.path.append({str(ROOT)!r})
for name, wanted in (("connections", "DuckDBConnectionManager"), ("environments.local", "DuckDBCursorWrapper")):
    sys.modules[f"dbt.adapters.duckdb.{{name}}"] = types.SimpleNamespace(**{{wanted: types.SimpleNamespace(execute=None)}})
sys.modules["dbt.cli.main"] = types.SimpleNamespace(dbtRunner=None)
"""
STAND_IN = Path(__file__).with_name("metrics_builds.py").read_text(encoding="utf-8")

slow = unittest.skipUnless(os.environ.get("STUDIO_TEST_METRICS") == "1", "Set STUDIO_TEST_METRICS=1 to break the project")


def without_dbt(payload):
    """Put the stand-in behind the supervisor of the warehouse stage. All other files stay as they are."""
    envelope = json.loads(payload)
    text = base64.b64decode(envelope["files"][SUPERVISOR]).decode()
    envelope["files"][SUPERVISOR] = base64.b64encode(f"{NO_DBT}{text.replace('if __name__', 'if False and __name__')}\n{STAND_IN}".encode()).decode()
    packages = {**acceptance.locked_packages(), "pip": "25.0.1"}
    return json.dumps(envelope).encode(), packages


def local(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for container.run with a local process. The guest program is the real one."""
    payload, packages = without_dbt(payload)
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder).resolve() / "project"
        source = container.GUEST.replace('Path("/tmp/project")', f"Path({str(target)!r})")
        assert source != container.GUEST
        result = subprocess.run([sys.executable, "-I", "-B", "-u", "-c", source], input=payload, capture_output=True, timeout=300)
    for line in result.stdout.splitlines():
        if b'"op":"runtime"' in line:
            line = json.dumps({**json.loads(line), "packages": packages}).encode()  # what the image holds
        on_line(line)
    return container.Outcome("exited", result.returncode, log=result.stderr.decode()[-container.MAX_LOG:])


@functools.cache
def evidence():
    return acceptance.unpack(json.loads((ROOT / "docs/evidence/metrics.json").read_text()))


def story_of(settings):
    """Return what a story with these settings publishes. The recorded runs have told the stories of all choices."""
    run = next(run for run in evidence()["designs"] if all(run["request"][name] == settings[name] for name in acceptance.SAFE))
    chosen = {name: settings[name] for name in SURPRISES}
    story = next(story for case, story in acceptance.told(run) if case == chosen)
    builds = [{**{name: value for name, value in build.items() if name not in SURPRISES}, "step": step}
              for step, (build, _, _) in enumerate(story, 1)]
    reports = [{**report, "step": step} for step, (_, report, _) in enumerate(story, 1)]
    exports = [{**files[settings["clock"], settings["export"]], "step": step} for step, (_, _, files) in enumerate(story, 1)]
    return {"builds": builds, "reports": reports, "exports": exports, "differences": exports[-1]["differences"],
            **{name: reports[-1][name] for name in ("cohort_day", "cohort_total", "refund")}}


def recorded(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for container.run by sending the recorded rows of the same choice. Edited files make no difference."""
    datasets = story_of(json.loads(payload)["parameters"])
    for line in (message(op="runtime", python="3.12.0", machine="test", packages=acceptance.locked_packages()),
                 *(line for name, rows in datasets.items() for line in output(f"{name}/part-00000.jsonl", rows)), DONE):
        on_line(line)
    return container.Outcome("exited", 0)


class LocalCase(unittest.TestCase):
    """Never ask Docker about images and containers that these tests do not have."""

    def setUp(self):
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.enterContext(patch("workspace_runner.container.pin", pinned))

    def record(self, plan, files=None):
        """Perform a part of the acceptance plan, optionally with other project files."""
        with tempfile.TemporaryDirectory() as root:
            return acceptance.unpack(acceptance.record(root, local, plan, files))
