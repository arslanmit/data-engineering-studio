import json
from pathlib import Path
import tempfile
import unittest

from delivery.practice import evaluate
from delivery.rehearse import rehearse


class DeliveryTest(unittest.TestCase):
    def test_rehearsal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate.json"
            path.write_text('{"players":2,"points":25}')
            trace = rehearse(path)["local_checks"]
            self.assertEqual(trace["failed health check"], "rolled back")
            self.assertEqual(trace["recovery"], "published")
            self.assertEqual(list(trace.values()).count("blocked"), 5)

    def test_gate(self):
        rules = dict(trigger="push", branch="main", requireChecks=True, verifyDigest=True)
        self.assertTrue(evaluate("gate", json.dumps(rules))["passed"])
        for key in ["requireChecks", "verifyDigest"]:
            self.assertFalse(evaluate("gate", json.dumps({**rules, key:False}))["passed"])

    def test_thresholds(self):
        spec = 'environment = "staging"\nmin_players = 2\nmin_points = 25'
        self.assertTrue(evaluate("thresholds", spec)["passed"])
        self.assertFalse(evaluate("thresholds", spec.replace("25","24"))["passed"])
        with self.assertRaises(ValueError):
            evaluate("thresholds", spec+'\nmodule "untrusted" {}')
