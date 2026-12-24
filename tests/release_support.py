"""Run the release project without containers, and stand in for the dbt container with the tables that it has built."""

import functools
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from release import acceptance
from release.lab import project_files
from tests.ingestion_support import local as local_python
from tests.warehouse_support import pinned
from tests.workspace_support import DONE, message, output, removed
from warehouse.lab import read_lines
from workspace_runner import container

slow = unittest.skipUnless(os.environ.get("STUDIO_TEST_RELEASE") == "1", "Set STUDIO_TEST_RELEASE=1 to run releases")


def warehouse(on_line):
    """Send the rows of input/tables.jsonl back as if dbt had just built them. The real run needs its image."""
    states = read_lines(project_files()[acceptance.TABLE_ROWS])
    builds = [{"step": step, "database": database, "first_load": first, "last_load": last, "full_refresh": full,
               "exit_status": 0, "tests": acceptance.warehouse.TESTS, "failed_tests": []}
              for step, (database, first, last, full) in enumerate(acceptance.WAREHOUSE_BUILDS, 1)]
    packages = acceptance.warehouse.locked_packages()
    for line in (message(op="runtime", python="3.12.0", machine="test", packages=packages),
                 *output("builds/part-00000.jsonl", builds), *output("states/part-00000.jsonl", states), DONE):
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
