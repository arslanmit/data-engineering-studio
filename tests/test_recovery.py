import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pipeline.recovery import create_ledger, run_demo, run_recovery, write_delivery


class RecoveryTest(unittest.TestCase):
    def test_restart_replays_committed_unacknowledged_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "ledger.sqlite3"
            report = run_recovery("committed", database)
            with closing(sqlite3.connect(database)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*), SUM(cents) FROM sales").fetchone(), (5, 2095))
                self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 5)
        self.assertEqual(report["checkpoint_before"], 2)
        self.assertEqual(report["persisted_before"], ["sale-101", "sale-102", "sale-103"])
        self.assertEqual(report["replayed_ids"], ["sale-103"])
        self.assertEqual(report["observed_ids"], report["expected_ids"])
        self.assertEqual(report["checkpoint_after"], 5)
        self.assertEqual(report["verified_cents"], 2095)
        self.assertTrue(report["verified"])

    def test_full_rewind_preserves_the_same_kpi(self):
        report = run_demo("beginning")
        self.assertEqual(report["replayed_ids"], ["sale-101", "sale-102", "sale-103"])
        self.assertEqual(report["verified_cents"], 2095)

    def test_skipping_an_unwritten_event_blocks_the_kpi(self):
        report = run_demo("optimistic")
        self.assertEqual(report["missing_ids"], ["sale-104"])
        self.assertEqual(report["checkpoint_after"], 3)
        self.assertIsNone(report["verified_cents"])
        self.assertFalse(report["verified"])

    def test_conflicting_duplicate_cannot_write_a_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.sqlite3"
            create_ledger(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertFalse(write_delivery(db, 1, "sale-101", 499))
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    write_delivery(db, 2, "sale-101", 999)
                with self.assertRaisesRegex(ValueError, "different event ID"):
                    write_delivery(db, 1, "sale-102", 299)
                self.assertEqual(db.execute("SELECT * FROM receipts").fetchall(), [(1, "sale-101")])
                self.assertEqual(db.execute("SELECT * FROM sales").fetchall(), [("sale-101", 499)])

    def test_invalid_restore_choice_fails(self):
        with self.assertRaisesRegex(ValueError, "Unknown"):
            run_demo("unverified")
