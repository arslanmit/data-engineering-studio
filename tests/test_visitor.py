import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from pipeline.visitor import DAY, grant, ingest, open_intake, purge, revoke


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
