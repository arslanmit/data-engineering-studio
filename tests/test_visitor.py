import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from pipeline.visitor import DAY, grant, ingest, mark_processed, open_intake, purge, revoke


class VisitorTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "visitor.sqlite3"
        self.db = self.enterContext(closing(open_intake(self.path)))
        self.now = 100000
        self.event = {"event_id": str(uuid4()), "mission": "purchase", "outcome": "passed",
                      "occurred_at": self.now}

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM visitor_events").fetchone()[0]

    def test_default_deny(self):
        for token in (None, uuid4().hex):
            self.assertEqual(ingest(self.db, token, self.event, now=self.now), "consent_required")
        self.assertEqual(self.count(), 0)

    def test_replay_after_reopen_and_conflicting_payload(self):
        token = grant(self.db, now=self.now)
        self.assertEqual(ingest(self.db, token, self.event, now=self.now), "accepted")
        with closing(open_intake(self.path)) as reopened:
            self.assertEqual(ingest(reopened, token, self.event, now=self.now + 1), "duplicate")
            self.assertEqual(ingest(reopened, token, self.event | {"outcome": "retry"}, now=self.now + 1),
                             "conflict")
        self.assertEqual(self.count(), 1)
        self.assertEqual(self.db.execute("SELECT source, accepted_at FROM visitor_events").fetchone(),
                         ("visitor", self.now))

    def test_invalid_payload_and_capture_times_never_write(self):
        token = grant(self.db, now=self.now)
        for changes in ({"source": "synthetic"}, {"mission": []}, {"occurred_at": True}, {"event_id": "name"}):
            with self.assertRaises(ValueError):
                ingest(self.db, token, self.event | changes, now=self.now)
        for timestamp in (self.now - 1, self.now + 1):
            self.assertEqual(ingest(self.db, token, self.event | {"occurred_at": timestamp}, now=self.now),
                             "outside_capture_window")
        self.assertEqual(self.count(), 0)

    def test_revocation_deletes_rows_and_blocks_resends(self):
        token = grant(self.db, now=self.now)
        other = grant(self.db, now=self.now)
        ingest(self.db, token, self.event, now=self.now)
        ingest(self.db, other, self.event, now=self.now)
        revoke(self.db, token)
        self.assertEqual(self.count(), 1)
        self.assertEqual(ingest(self.db, token, self.event, now=self.now), "consent_required")
        self.assertEqual(ingest(self.db, other, self.event, now=self.now), "duplicate")

    def test_replay_never_extends_raw_retention(self):
        token = grant(self.db, now=self.now)
        ingest(self.db, token, self.event, now=self.now + 10)
        self.assertEqual(ingest(self.db, token, self.event, now=self.now + DAY - 1), "duplicate")
        self.assertEqual(ingest(self.db, token, self.event, now=self.now + DAY), "consent_required")
        self.assertEqual(purge(self.db, now=self.now + DAY), 0)
        self.assertEqual(purge(self.db, now=self.now + DAY + 10), 1)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM consent").fetchone()[0], 0)

    def test_processed_payload_is_deleted_and_receipt_prevents_recreation(self):
        token = grant(self.db, now=self.now, retention="after_processing")
        ingest(self.db, token, self.event, now=self.now)
        self.assertTrue(mark_processed(self.db, token, self.event["event_id"], now=self.now + 1))
        self.assertEqual(self.count(), 0)
        with closing(open_intake(self.path)) as reopened:
            self.assertEqual(ingest(reopened, token, self.event, now=self.now + 2), "duplicate")
            self.assertEqual(ingest(reopened, token, self.event | {"outcome": "retry"}, now=self.now + 2),
                             "conflict")
        self.assertEqual(self.count(), 0)
        purge(self.db, now=self.now + DAY)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM processed_receipts").fetchone(), (0,))

    def test_seven_day_retention_does_not_extend_consent(self):
        token = grant(self.db, now=self.now, retention="7d")
        ingest(self.db, token, self.event, now=self.now)
        self.assertFalse(mark_processed(self.db, token, self.event["event_id"], now=self.now))
        self.assertEqual(ingest(self.db, token, self.event, now=self.now + DAY), "consent_required")
        self.assertEqual(purge(self.db, now=self.now + 7 * DAY - 1), 0)
        self.assertEqual(purge(self.db, now=self.now + 7 * DAY), 1)

    def test_unprocessed_rows_expire_and_revocation_removes_receipts(self):
        token = grant(self.db, now=self.now, retention="after_processing")
        ingest(self.db, token, self.event, now=self.now)
        extra = self.event | {"event_id": str(uuid4())}
        ingest(self.db, token, extra, now=self.now)
        mark_processed(self.db, token, self.event["event_id"], now=self.now)
        revoke(self.db, token)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM processed_receipts").fetchone(), (0,))
        token = grant(self.db, now=self.now, retention="after_processing")
        ingest(self.db, token, self.event, now=self.now)
        self.assertEqual(purge(self.db, now=self.now + DAY), 1)

    def test_legacy_store_retains_rows_and_defaults_to_24h(self):
        legacy = self.path.with_name("legacy.sqlite3")
        with closing(sqlite3.connect(legacy)) as db:
            db.executescript("""
                CREATE TABLE consent (token_hash TEXT PRIMARY KEY, starts INTEGER NOT NULL, expires INTEGER NOT NULL);
                CREATE TABLE visitor_events (
                    token_hash TEXT NOT NULL REFERENCES consent(token_hash) ON DELETE CASCADE,
                    event_id TEXT NOT NULL, source TEXT NOT NULL,
                    accepted_at INTEGER NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY (token_hash, event_id)
                );
                INSERT INTO consent VALUES ('legacy', 100000, 186400);
                INSERT INTO visitor_events VALUES ('legacy', 'legacy-event', 'visitor', 100000, '{}');
            """)
        with closing(open_intake(legacy)) as db:
            self.assertEqual(db.execute("SELECT retention FROM consent").fetchone(), ("24h",))
            self.assertEqual(db.execute("SELECT payload FROM visitor_events").fetchone(), ("{}",))
            self.assertEqual(purge(db, now=186399), 0)
            self.assertEqual(purge(db, now=186400), 1)

    def test_periodic_sweep_reads_fresh_time_without_extending_retention(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import json

        from pipeline.visitor import purge_loop

        for retention in ("24h", "7d"):
            token = grant(self.db, now=self.now, retention=retention)
            ingest(self.db, token, self.event, now=self.now)
        moments = iter([self.now + DAY - 1, self.now + DAY, self.now + DAY + 1])
        delays = []
        output = StringIO()
        with redirect_stdout(output):
            purge_loop(self.db, 1, 3, clock=lambda: next(moments), sleep=delays.append)
        self.assertEqual([json.loads(line)["removed_raw_events"] for line in output.getvalue().splitlines()],
                         [0, 1, 0])
        self.assertEqual(delays, [1, 1])
        self.assertEqual(self.count(), 1)
