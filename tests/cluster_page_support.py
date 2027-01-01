"""Play recorded stories of the cluster project without a cluster."""

import functools
import json
import unittest
from unittest.mock import patch

from cluster import lab
from cluster.acceptance import settings_of
from tests.warehouse_support import pinned
from tests.workspace_support import DONE, ROOT, message, output, removed
from workspace_runner.container import Outcome


@functools.cache
def evidence():
    return json.loads((ROOT / "docs/evidence/cluster.json").read_text(encoding="utf-8"))


def story_of(settings):
    """Return the recorded rows of the story with the same choices. Decisions of another incident make no difference."""
    asked = lab.told({**settings_of({}), **settings})
    return next(run["datasets"] for run in evidence()["stories"] if all(asked[name] == value for name, value in settings_of(run["request"]).items()))


def lines_of(datasets):
    """Return the messages of a run with these rows, in the order of cluster.runner: the steps come first."""
    names = sorted(datasets, key=lambda name: name != "steps")
    return [message(op="runtime", python="3.12.0", machine="test", packages={}),
            *(line for name in names if datasets[name] for line in output(f"{name}/part-00000.jsonl", datasets[name])), DONE]


def recorded(store_id, run_id, payload, limits, cancel, on_line):
    """Stand in for cluster.runner.run by sending the recorded rows of the same choice. Edited files make no difference."""
    for line in lines_of(story_of(json.loads(payload)["parameters"])):
        on_line(line)
    return Outcome("exited", 0)


class LocalCase(unittest.TestCase):
    """Never ask Docker about images, containers and networks that these tests do not have. The runner is recorded() until a test sets another one."""

    def setUp(self):
        self.runner = recorded
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.enterContext(patch("workspace_runner.container.pin", pinned))
        self.enterContext(patch("cluster.runner.remove", removed))
        self.enterContext(patch("cluster.lab.bury", lambda: None))
        self.enterContext(patch("cluster.runner.run", lambda *arguments: self.runner(*arguments)))
