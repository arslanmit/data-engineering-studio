"""Run the release project without containers, and stand in for the dbt container with the tables that it has built."""

import functools
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from release import acceptance, recorded
from release.reconcile import TABLES
from tests.ingestion_support import local as local_python
from tests.warehouse_support import pinned
from tests.workspace_support import DONE, message, output, removed
from workspace_runner import container

slow = unittest.skipUnless(os.environ.get("STUDIO_TEST_RELEASE") == "1", "Set STUDIO_TEST_RELEASE=1 to run releases")


@functools.cache
def rebuilt():
    """Return rows that dbt could have published. Each build signs all of its rows here."""
    files = acceptance.project_files()
    states = [{name: recorded.ordered(name, [
        {**row["row"], **({"build": step} if name in ("dim_player", "fct_award") else {})}
        for row in acceptance.read_lines(files[acceptance.TABLE_ROWS]) if (row["step"], row["table"]) == (step, name)])
        for name in TABLES} for step in range(1, len(recorded.WAREHOUSE_BUILDS) + 1)]
    rows = [{"step": step, "table": name, "row": row} for step, state in enumerate(states, 1) for name in TABLES
            for row in state[name]]
    return {"builds": [*recorded.reports(states)], "states": rows, **states[-1]}


def warehouse(on_line):
    """Send the rows back that dbt must build. The real run needs its image."""
    packages = acceptance.warehouse.locked_packages()
    for line in (message(op="runtime", python="3.12.0", machine="test", packages=packages),
                 *(line for name, rows in rebuilt().items() for line in output(f"{name}/part-00000.jsonl", rows)),
                 DONE):
        on_line(line)
    return container.Outcome("exited", 0)


def local(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for container.run. Everything except dbt really runs, in a local process."""
    if "dbt_project.yml" in json.loads(payload)["files"]:
        return warehouse(on_line)
    # A busy computer may need more time than a container gets. No check depends on it.
    return local_python(store_id, run_id, payload, {**limits, "timeout_seconds": 600}, cancel, on_line)


def record(plan, files=None):
    """Perform a part of the acceptance plan, optionally with other project files."""
    with (patch("workspace_runner.container.remove", removed), patch("workspace_runner.container.pin", pinned),
          tempfile.TemporaryDirectory() as root):
        return acceptance.record(root, local, plan, files)


@functools.cache
def whole_evidence():
    """Perform the whole plan once for all tests. Return text, so that nobody can change it for the others."""
    return json.dumps(record(acceptance.PLAN))


class LocalCase(unittest.TestCase):
    """Never ask Docker about images and containers that these tests do not have."""

    def setUp(self):
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.enterContext(patch("workspace_runner.container.pin", pinned))
