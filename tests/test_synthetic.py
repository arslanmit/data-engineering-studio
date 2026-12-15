import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from pipeline.synthetic import consume, open_stream, produce, status


class SyntheticTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "synthetic.sqlite3"

    def test_restart_retains_ids_and_checkpoint_without_double_counting(self):
        with closing(open_stream(self.path)) as db:
            produce(db, 5)
            consume(db, 3)
            previous = db.execute("SELECT event_id FROM events ORDER BY sequence").fetchall()
        with closing(open_stream(self.path)) as db:
            self.assertEqual(produce(db, 4)["first_sequence"], 6)
            self.assertEqual(consume(db, 100)["processed"], 6)
            self.assertEqual(consume(db, 100)["processed"], 0)
            self.assertEqual(db.execute("SELECT event_id FROM events WHERE sequence <= 5 ORDER BY sequence").fetchall(),
                             previous)
            result = status(db)
            self.assertEqual((result["produced"], result["processed"], result["lag"]), (9, 9, 0))
            self.assertEqual((result["purchases"], result["revenue_cents"]), (3, 1397))
            self.assertEqual(datetime.fromisoformat(result["latest_event_at"]).utcoffset(), timedelta(0))

    def test_source_constraint_rejects_other_event_categories(self):
        with closing(open_stream(self.path)) as db:
            produce(db, 3)
            self.assertEqual(db.execute("SELECT DISTINCT source FROM events").fetchall(), [("synthetic",)])
            with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK constraint"):
                with db:
                    db.execute("UPDATE events SET source = 'visitor' WHERE sequence = 1")

    def test_missing_sequence_blocks_checkpoint_and_partial_metrics(self):
        with closing(open_stream(self.path)) as db:
            produce(db, 5)
            with db:
                db.execute("DELETE FROM events WHERE sequence = 3")
            with self.assertRaisesRegex(ValueError, "Missing event"):
                consume(db, 5)
            result = status(db)
            self.assertEqual((result["last_sequence"], result["processed"], result["revenue_cents"]), (0, 0, 0))

    def test_parallel_producers_and_consumers_conserve_events(self):
        def batch(operation):
            with closing(open_stream(self.path)) as db:
                return operation(db, 25)

        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(batch, [produce] * 8))
            list(executor.map(batch, [consume] * 8))
        with closing(open_stream(self.path)) as db:
            result = status(db)
            total, unique, purchases, cents = db.execute("""
                SELECT COUNT(*), COUNT(DISTINCT event_id), SUM(event_type = 'purchase'), SUM(revenue_cents)
                FROM events
            """).fetchone()
        self.assertEqual((total, unique, result["processed"], result["lag"]), (200, 200, 200, 0))
        self.assertEqual((result["purchases"], result["revenue_cents"]), (purchases, cents))

    def test_batch_bounds(self):
        with closing(open_stream(self.path)) as db:
            for size in (0, 1001, True):
                for operation in (produce, consume):
                    with self.subTest(size=size, operation=operation), self.assertRaises(ValueError):
                        operation(db, size)
