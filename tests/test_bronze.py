import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from pipeline.bronze import archive
from pipeline.synthetic import open_stream, produce

HOUR = "2026-01-06T11:00Z"
CLOSED = datetime(2026, 1, 6, 12, tzinfo=timezone.utc)


class BronzeTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = tmp / "synthetic.sqlite3"
        self.root = tmp / "bronze"
        self.db = self.enterContext(closing(open_stream(self.source)))
        produce(self.db, 6)
        with self.db:
            self.db.execute("UPDATE events SET occurred_at = '2026-01-06T11:00:00.000+00:00' WHERE sequence <= 5")
            self.db.execute("UPDATE events SET occurred_at = '2026-01-06T12:00:00.000+00:00' WHERE sequence = 6")

    def test_hour_boundary_and_idempotent_reopen(self):
        first = archive(self.source, self.root, HOUR, now=CLOSED)
        second = archive(self.source, self.root, HOUR, now=CLOSED)
        self.assertEqual((first["status"], second["status"], first["rows"]), ("created", "unchanged", 5))
        self.assertEqual(first["parquet_sha256"], second["parquet_sha256"])
        with duckdb.connect() as db:
            output = db.read_parquet(str(Path(first["partition"]) / "events.parquet")).order("sequence").fetchall()
        self.assertEqual(output, self.db.execute("SELECT * FROM events WHERE sequence <= 5 ORDER BY sequence").fetchall())

    def test_open_and_empty_hours_are_blocked(self):
        with self.assertRaisesRegex(ValueError, "open"):
            archive(self.source, self.root, HOUR, now=CLOSED.replace(hour=11))
        with self.assertRaisesRegex(ValueError, "No source"):
            archive(self.source, self.root, "2026-01-06T10:00Z", now=CLOSED)
        self.assertFalse(self.root.exists())

    def test_changed_source_never_overwrites_existing_partition(self):
        first = archive(self.source, self.root, HOUR, now=CLOSED)
        parquet = Path(first["partition"]) / "events.parquet"
        original = parquet.read_bytes()
        with self.db:
            self.db.execute("UPDATE events SET revenue_cents = 777 WHERE sequence = 3")
        with self.assertRaisesRegex(ValueError, "differs from"):
            archive(self.source, self.root, HOUR, now=CLOSED)
        self.assertEqual(parquet.read_bytes(), original)

    def test_changed_parquet_is_blocked_without_replacement(self):
        first = archive(self.source, self.root, HOUR, now=CLOSED)
        parquet = Path(first["partition"]) / "events.parquet"
        parquet.write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "checksum"):
            archive(self.source, self.root, HOUR, now=CLOSED)
        self.assertEqual(parquet.read_bytes(), b"broken")
