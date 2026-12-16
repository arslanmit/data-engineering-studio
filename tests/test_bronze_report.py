import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from pipeline.bronze import archive
from pipeline.bronze_report import report
from pipeline.synthetic import open_stream, produce

START = "2026-01-06T11:00Z"
SECOND = "2026-01-06T12:00Z"
END = "2026-01-06T13:00Z"
NOW = datetime(2026, 1, 6, 13, tzinfo=timezone.utc)


class BronzeReportTest(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.database = folder / "events.sqlite3"
        self.root = folder / "bronze"
        self.db = self.enterContext(closing(open_stream(self.database)))
        produce(self.db, 6)
        with self.db:
            self.db.execute("UPDATE events SET occurred_at='2026-01-06T11:00:00.000+00:00' WHERE sequence<=3")
            self.db.execute("UPDATE events SET occurred_at='2026-01-06T12:00:00.000+00:00' WHERE sequence>3")
        archive(self.database, self.root, START, now=NOW)

    def test_complete_range(self):
        archive(self.database, self.root, SECOND, now=NOW)
        result = report(self.root, START, END)
        self.assertEqual((result["hours"], result["events"], result["players"], result["purchases"],
                          result["revenue_cents"]), (2, 6, 2, 2, 798))

    def test_missing_range_blocks_report(self):
        with self.assertRaisesRegex(ValueError, "Missing Bronze partition"):
            report(self.root, START, END)

    def test_corrupt_parquet_blocks_report(self):
        partition = archive(self.database, self.root, SECOND, now=NOW)["partition"]
        (Path(partition) / "events.parquet").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            report(self.root, START, END)

    def test_duplicate_across_individually_valid_snapshots_blocks_report(self):
        with self.db:
            self.db.execute("UPDATE events SET occurred_at='2026-01-06T12:00:00.000+00:00' WHERE sequence=1")
        archive(self.database, self.root, SECOND, now=NOW)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            report(self.root, START, END)

    def test_archive_ranges_group_contiguous_hours_and_preserve_gaps(self):
        from pipeline.bronze_report import available_ranges

        for hour in (10, 12, 14):
            partition = self.root / "date=2026-01-06" / f"hour={hour}"
            partition.mkdir()
            (partition / "manifest.json").touch()
            if hour != 10:
                (partition / "events.parquet").touch()
        self.assertEqual(available_ranges(self.root), [
            {"start": "2026-01-06T14:00Z", "end_exclusive": "2026-01-06T15:00Z", "hours": 1},
            {"start": START, "end_exclusive": END, "hours": 2},
        ])
