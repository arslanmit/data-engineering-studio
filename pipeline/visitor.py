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
RETENTION = ("after_processing", "24h", "7d")
MISSIONS = {"purchase", "traffic", "packets", "recovery", "revenue", "incident"}
OUTCOMES = {"passed", "retry"}


def open_intake(path):
    db = sqlite3.connect(path, timeout=10)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
            CREATE TABLE IF NOT EXISTS consent (
                token_hash TEXT PRIMARY KEY, starts INTEGER NOT NULL, expires INTEGER NOT NULL,
                retention TEXT NOT NULL DEFAULT '24h' CHECK (retention IN ('after_processing','24h','7d'))
            )
            """)
            if "retention" not in {row[1] for row in db.execute("PRAGMA table_info(consent)")}:
                db.execute("""ALTER TABLE consent ADD COLUMN retention TEXT NOT NULL
                    DEFAULT '24h' CHECK (retention IN ('after_processing','24h','7d'))""")
            db.execute("""
            CREATE TABLE IF NOT EXISTS visitor_events (
                token_hash TEXT NOT NULL REFERENCES consent(token_hash) ON DELETE CASCADE,
                event_id TEXT NOT NULL, source TEXT NOT NULL CHECK (source = 'visitor'),
                accepted_at INTEGER NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY (token_hash, event_id)
            )
            """)
            db.execute("""
            CREATE TABLE IF NOT EXISTS processed_receipts (
                token_hash TEXT NOT NULL REFERENCES consent(token_hash) ON DELETE CASCADE,
                event_id TEXT NOT NULL, payload_hash TEXT NOT NULL,
                PRIMARY KEY (token_hash, event_id)
            )
            """)
    except Exception:
        db.close()
        raise
    return db


def digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def grant(db, *, now, retention="24h"):
    """Create a disposable grant after the caller records explicit opt-in."""
    if retention not in RETENTION:
        raise ValueError("Unknown retention policy")
    token = uuid4().hex
    with db:
        db.execute("INSERT INTO consent VALUES (?, ?, ?, ?)", (digest(token), now, now + DAY, retention))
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
        receipt = db.execute(
            "SELECT payload_hash FROM processed_receipts WHERE token_hash = ? AND event_id = ?",
            (key, event["event_id"]),
        ).fetchone()
        if receipt is not None:
            return "duplicate" if receipt[0] == digest(payload) else "conflict"
        db.execute("INSERT INTO visitor_events VALUES (?, ?, 'visitor', ?, ?)",
                   (key, event["event_id"], now, payload))
        return "accepted"


def mark_processed(db, token, event_id, *, now):
    """Acknowledge completed processing and discard the payload when requested."""
    key = digest(token)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""
            SELECT payload, expires FROM visitor_events JOIN consent USING (token_hash)
            WHERE token_hash = ? AND event_id = ? AND retention = 'after_processing'
              AND accepted_at <= ? AND accepted_at > ?
        """, (key, event_id, now, now - DAY)).fetchone()
        if row is None:
            return False
        if now < row[1]:
            db.execute("INSERT INTO processed_receipts VALUES (?, ?, ?)",
                       (key, event_id, digest(row[0])))
        db.execute("DELETE FROM visitor_events WHERE token_hash = ? AND event_id = ?", (key, event_id))
        return True


def revoke(db, token):
    """Close the grant and delete its raw events in one transaction."""
    with db:
        db.execute("DELETE FROM consent WHERE token_hash = ?", (digest(token),))


def purge(db, *, now):
    """Remove expired raw events and replay receipts. Return raw rows removed."""
    with db:
        removed = db.execute("""
            DELETE FROM visitor_events WHERE accepted_at <= ? - CASE
                WHEN (SELECT retention FROM consent WHERE consent.token_hash = visitor_events.token_hash) = '7d'
                THEN ? ELSE ? END
        """, (now, 7 * DAY, DAY)).rowcount
        db.execute("""
            DELETE FROM processed_receipts WHERE token_hash IN
                (SELECT token_hash FROM consent WHERE expires <= ?)
        """, (now,))
        db.execute("""
            DELETE FROM consent WHERE expires <= ?
                AND NOT EXISTS (SELECT 1 FROM visitor_events WHERE visitor_events.token_hash = consent.token_hash)
        """, (now,))
    return removed


def local_demo(retention="24h"):
    now = int(time.time())
    event = {"event_id": str(uuid4()), "mission": "purchase", "outcome": "passed", "occurred_at": now}
    with TemporaryDirectory(prefix="data-odyssey-consent-") as directory:
        path = Path(directory) / "visitors.sqlite3"
        with closing(open_intake(path)) as db:
            denied = ingest(db, None, event, now=now)
            token = grant(db, now=now, retention=retention)
            accepted = ingest(db, token, event, now=now)
        with closing(open_intake(path)) as db:
            deleted = mark_processed(db, token, event["event_id"], now=now + 1)
            replay = ingest(db, token, event, now=now + 1)
            conflict = ingest(db, token, event | {"outcome": "retry"}, now=now + 1)
            before = db.execute("SELECT COUNT(*) FROM visitor_events").fetchone()[0]
            revoke(db, token)
            after = db.execute("SELECT COUNT(*) FROM visitor_events").fetchone()[0]
            return {"retention": retention, "deleted_after_processing": deleted, "without_consent": denied, "explicit_grant": accepted, "reopened_replay": replay,
                    "changed_replay": conflict, "rows_before_revoke": before, "rows_after_revoke": after,
                    "replay_after_revoke": ingest(db, token, event, now=now + 2)}


def purge_loop(db, interval, cycles, *, clock=time.time, sleep=time.sleep):
    """Sweep immediately, then periodically until the requested count or interruption."""
    completed = 0
    while cycles is None or completed < cycles:
        now = int(clock())
        print(json.dumps({"checked_at": now, "removed_raw_events": purge(db, now=now)}), flush=True)
        completed += 1
        if cycles is None or completed < cycles:
            sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--purge-db", type=Path, help="Existing visitor store")
    parser.add_argument("--interval-seconds", type=int, help="Repeat cleanup at this interval (1–86400)")
    parser.add_argument("--cycles", type=int, help="Limit periodic runs for verification")
    parser.add_argument("--retention", choices=RETENTION, default="24h", help="Policy for the temporary demo")
    args = parser.parse_args()
    if args.interval_seconds is not None and (not args.purge_db or not 1 <= args.interval_seconds <= DAY):
        parser.error("Periodic cleanup requires --purge-db and an interval from 1 to 86400 seconds")
    if args.cycles is not None and (args.interval_seconds is None or args.cycles < 1):
        parser.error("--cycles requires an interval and a positive count")
    if args.purge_db:
        if not args.purge_db.is_file():
            parser.error("The visitor database does not exist")
        with closing(sqlite3.connect(args.purge_db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not {"consent", "visitor_events"} <= names:
                parser.error("The database is not a visitor store")
        try:
            with closing(open_intake(args.purge_db)) as db:
                purge_loop(db, args.interval_seconds, args.cycles if args.interval_seconds else 1)
        except KeyboardInterrupt:
            pass
    else:
        print(json.dumps(local_demo(args.retention), indent=2))
