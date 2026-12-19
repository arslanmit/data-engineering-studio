import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline.reliability import run


class ReliabilityTest(unittest.TestCase):
    def test_late_event_rebuilds_only_its_original_hour(self):
        result = run("late")
        self.assert_recovery(result, "archive", "snapshot_mismatch", 7)
        self.assertEqual(result["metrics"]["players"], 3)

    def test_missing_partition_blocks_report_then_backfills(self):
        self.assert_recovery(run("missing"), "report", "missing", 6)

    def test_corrupted_partition_blocks_report_then_backfills(self):
        self.assert_recovery(run("corrupt"), "report", "checksum", 6)

    def test_workspace_removed_after_success_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            def workspace(**kwargs):
                return tempfile.TemporaryDirectory(dir=directory, **kwargs)

            with patch("pipeline.reliability.TemporaryDirectory", side_effect=workspace):
                run("missing")
                self.assertEqual(list(Path(directory).iterdir()), [])
                with patch("pipeline.reliability.cycle", side_effect=RuntimeError("fixture failure")):
                    with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                        run("corrupt")
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_unknown_scenario_is_rejected_before_workspace_creation(self):
        with patch("pipeline.reliability.TemporaryDirectory") as workspace:
            with self.assertRaisesRegex(ValueError, "Unknown reliability scenario"):
                run("../bronze")
            workspace.assert_not_called()

    def assert_recovery(self, result, gate, reason, expected_count):
        self.assertEqual(result["before"], 6)
        self.assertEqual(result["after"], expected_count)
        self.assertEqual(result["gate"], gate)
        self.assertEqual(result["blocked_reason"], reason)
        self.assertEqual(result["recovery_statuses"], ["created", "unchanged"])
        self.assertTrue(result["blocked"])
        self.assertTrue(result["recovered"])
        self.assertTrue(result["idempotent"])
        self.assertEqual(result["metrics"]["purchases"], 2)
        self.assertEqual(result["metrics"]["revenue_cents"], 798)
        self.assertEqual(len(result["steps"]), 6)
