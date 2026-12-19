"""The public comparison must fail closed if evidence changes."""

import json
import unittest
from pathlib import Path

from streaming.verify import validate


class StreamingCapture(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "docs/evidence/streaming.json"
        self.capture = json.loads(path.read_text())
        validate(self.capture)

    def test_modeled_results_rejected(self):
        self.capture["source"] = "simulation"
        with self.assertRaisesRegex(ValueError, "origin"):
            validate(self.capture)

    def test_stale_group_commit_rejected(self):
        self.capture["cases"]["optimized"]["group_lag_after"] = 1
        with self.assertRaisesRegex(ValueError, "drain"):
            validate(self.capture)

    def test_duplicate_on_restart_rejected(self):
        self.capture["cases"]["baseline"]["recovery"]["duplicates"] = 1
        with self.assertRaisesRegex(ValueError, "delivery"):
            validate(self.capture)

    def test_latency_order_checked(self):
        self.capture["cases"]["baseline"]["stages_ms"]["produce_ack"]["p99"] = -1
        with self.assertRaisesRegex(ValueError, "produce_ack"):
            validate(self.capture)
