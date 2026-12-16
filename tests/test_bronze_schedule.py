import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from pipeline.bronze_schedule import cycle
from pipeline.synthetic import open_stream, produce

NOW = datetime(2026, 1, 6, 13, 37, tzinfo=timezone.utc)


class BronzeScheduleTest(unittest.TestCase):
    def test_missing_hour_can_recover_and_open_hour_is_excluded(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source = folder / "events.sqlite3"
        root = folder / "bronze"
        with closing(open_stream(source)) as db:
            produce(db, 3)
            with db:
                db.execute("UPDATE events SET occurred_at='2026-01-06T11:00:00.000+00:00' WHERE sequence=1")
                db.execute("UPDATE events SET occurred_at='2026-01-06T13:00:00.000+00:00' WHERE sequence>1")
            first = cycle(source, root, now=NOW, lookback=2)
            self.assertFalse(first["ok"])
            self.assertEqual([x["status"] for x in first["hours"]], ["created", "missing_source"])
            self.assertFalse((root / "date=2026-01-06/hour=13").exists())
            with db:
                db.execute("UPDATE events SET occurred_at='2026-01-06T12:00:00.000+00:00' WHERE sequence=2")
            retry = cycle(source, root, now=NOW, lookback=2)
            self.assertTrue(retry["ok"])
            self.assertEqual([x["status"] for x in retry["hours"]], ["unchanged", "created"])
            file = Path(retry["hours"][0]["partition"]) / "events.parquet"
            file.write_bytes(b"corrupted")
            blocked = cycle(source, root, now=NOW, lookback=2)
            self.assertFalse(blocked["ok"])
            self.assertEqual([x["status"] for x in blocked["hours"]], ["blocked", "unchanged"])
            self.assertEqual(file.read_bytes(), b"corrupted")

    def test_nonexistent_source_is_blocked_not_an_empty_hour(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        result = cycle(folder / "missing.sqlite3", folder / "bronze", now=NOW, lookback=1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["hours"][0]["status"], "blocked")
