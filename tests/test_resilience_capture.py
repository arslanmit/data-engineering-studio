"""Mutations of the recorded run must block publication."""

import json
import unittest
from pathlib import Path

from streaming.resilience import validate


class ResilienceEvidence(unittest.TestCase):
    def test_reject_incomplete_measurements(self):
        raw = (Path(__file__).resolve().parents[1] / "docs/evidence/resilience.json").read_text()
        validate(json.loads(raw))
        for path, invalid in (
            (("source",), "simulation"),
            (("kafka", "rebalance", "partition_counts"), [[3], [3, 0], [3]]),
            (("kafka", "schema", "dlq_records"), 0),
            (("kafka", "idempotence", "enabled"), False),
            (("spark", "crash", "exit_code"), 0),
            (("spark", "crash", "duplicate_ids"), 1),
            (("spark", "crash", "same_query_id"), False),
            (("spark", "watermark", "dropped_late"), 0),
            (("benchmark", "warmups"), 0),
            (("benchmark", "trials", 1, "route"), "baseline"),
            (("benchmark", "trials", 2, "restart_seconds"), 0),
            (("failover", "verified_messages"), 1),
        ):
            with self.subTest(path=path):
                report = json.loads(raw)
                target = report
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = invalid
                with self.assertRaises(ValueError):
                    validate(report)
