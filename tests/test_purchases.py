import tempfile
import unittest
from pathlib import Path

import duckdb

from pipeline.purchases import FIXTURE, read_deliveries, reconcile


class PurchasesTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.bronze = Path(directory) / "bronze.parquet"
        self.demo = list(read_deliveries(FIXTURE))

    def test_equal_amount_distinct_ids(self):
        self.assertEqual(reconcile(self.demo, bronze_file=self.bronze), {
            "deliveries": 3, "sales": 2, "raw_cents": 1497, "revenue_cents": 998,
        })
        with duckdb.connect(":memory:") as database:
            rows = database.read_parquet(str(self.bronze)).order("delivery_index").fetchall()
        self.assertEqual(rows, [(0, "A", 499), (1, "B", 499), (2, "A", 499)])

    def test_replay_preserves_revenue(self):
        report = reconcile(list(reversed(self.demo)) * 2, bronze_file=self.bronze)
        self.assertEqual((report["deliveries"], report["sales"], report["revenue_cents"]), (6, 2, 998))

    def test_conflict_blocks_revenue(self):
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            reconcile((*self.demo, {"transaction_id": "A", "cents": 500}), bronze_file=self.bronze)

    def test_invalid_amount_never_enters_bronze(self):
        with self.assertRaisesRegex(ValueError, "Invalid amount"):
            reconcile([{"transaction_id": "A", "cents": True}], bronze_file=self.bronze)
        self.assertFalse(self.bronze.exists())

    def test_missing_field_never_enters_bronze(self):
        with self.assertRaisesRegex(ValueError, "Expected"):
            reconcile([{"transaction_id": "A"}], bronze_file=self.bronze)
        self.assertFalse(self.bronze.exists())

    def test_empty_input(self):
        self.assertEqual(reconcile([], bronze_file=self.bronze)["revenue_cents"], 0)
