"""Local visitor consent and synthetic demo-event intake."""

import argparse
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

DAY = 86_400
MISSIONS = {"purchase", "traffic", "packets", "recovery", "revenue", "incident"}
OUTCOMES = {"passed", "retry"}


def open_intake(path):
    db = sqlite3.connect(path, timeout=10)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS consent (
                token_hash TEXT PRIMARY KEY, starts INTEGER NOT NULL, expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS visitor_events (
                token_hash TEXT NOT NULL REFERENCES consent(token_hash) ON DELETE CASCADE,
                event_id TEXT NOT NULL, source TEXT NOT NULL CHECK (source = 'visitor'),
                accepted_at INTEGER NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY (token_hash, event_id)
            );
        """)
    except Exception:
        db.close()
        raise
    return db


def digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def grant(db, *, now):
    """Create a disposable grant after the caller records explicit opt-in."""
    token = uuid4().hex
    with db:
        db.execute("INSERT INTO consent VALUES (?, ?, ?)", (digest(token), now, now + DAY))
    return token


def canonical(event):
    if not isinstance(event, dict) or event.keys() != {"event_id", "mission", "outcome", "occurred_at"}:
        raise ValueError("Unexpected event fields")
    event_id = event["event_id"]
    if not isinstance(event_id, str) or len(event_id) != 36 or str(UUID(event_id)) != event_id:
        raise ValueError("Expected a canonical UUID")
    if not isinstance(event["mission"], str) or event["mission"] not in MISSIONS:
        raise ValueError("Unknown mission")
    if not isinstance(event["outcome"], str) or event["outcome"] not in OUTCOMES:
        raise ValueError("Unknown outcome")
    if type(event["occurred_at"]) is not int:
        raise ValueError("Expected integer UTC seconds")
    return json.dumps(event, sort_keys=True, separators=(",", ":"))


def ingest(db, token, event, *, now):
    if not token:
        return "consent_required"
    key = digest(token)
    with db:
        db.execute("BEGIN IMMEDIATE")
        consent = db.execute("SELECT starts, expires FROM consent WHERE token_hash = ?", (key,)).fetchone()
        if consent is None or not consent[0] <= now < consent[1]:
            return "consent_required"
        payload = canonical(event)
        if not max(consent[0], now - DAY + 1) <= event["occurred_at"] <= now:
            return "outside_capture_window"
        row = db.execute(
            "SELECT payload FROM visitor_events WHERE token_hash = ? AND event_id = ?",
            (key, event["event_id"]),
        ).fetchone()
        if row is not None:
            return "duplicate" if row[0] == payload else "conflict"
        db.execute("INSERT INTO visitor_events VALUES (?, ?, 'visitor', ?, ?)",
                   (key, event["event_id"], now, payload))
        return "accepted"


def revoke(db, token):
    """Close the grant and delete its raw events in one transaction."""
    with db:
        db.execute("DELETE FROM consent WHERE token_hash = ?", (digest(token),))


def purge(db, *, now):
    """Delete events after 24 hours and expired grants with no remaining events."""
    with db:
        removed = db.execute("DELETE FROM visitor_events WHERE accepted_at <= ?", (now - DAY,)).rowcount
        db.execute("""
            DELETE FROM consent WHERE expires <= ?
                AND NOT EXISTS (SELECT 1 FROM visitor_events WHERE visitor_events.token_hash = consent.token_hash)
        """, (now,))
    return removed


def local_demo():
    now = int(time.time())
    event = {"event_id": str(uuid4()), "mission": "purchase", "outcome": "passed", "occurred_at": now}
    with TemporaryDirectory(prefix="data-odyssey-consent-") as directory:
        path = Path(directory) / "visitors.sqlite3"
        with closing(open_intake(path)) as db:
            denied = ingest(db, None, event, now=now)
            token = grant(db, now=now)
            accepted = ingest(db, token, event, now=now)
        with closing(open_intake(path)) as db:
            replay = ingest(db, token, event, now=now + 1)
            conflict = ingest(db, token, event | {"outcome": "retry"}, now=now + 1)
            before = db.execute("SELECT COUNT(*) FROM visitor_events").fetchone()[0]
            revoke(db, token)
            after = db.execute("SELECT COUNT(*) FROM visitor_events").fetchone()[0]
            return {"without_consent": denied, "explicit_grant": accepted, "reopened_replay": replay,
                    "changed_replay": conflict, "rows_before_revoke": before, "rows_after_revoke": after,
                    "replay_after_revoke": ingest(db, token, event, now=now + 2)}


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(local_demo(), indent=2))
