"""Exercise a commit-before-acknowledgement interruption with a durable local ledger."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

STREAM = (
    ("sale-101", 499),
    ("sale-102", 299),
    ("sale-103", 499),
    ("sale-104", 199),
    ("sale-105", 599),
)
INTERRUPTED_OFFSET = 3
CHOICES = ("committed", "beginning", "optimistic")


class AcknowledgementLost(Exception):
    """The sink committed, but the source acknowledgement did not happen."""


def create_ledger(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE sales (event_id TEXT PRIMARY KEY, cents INTEGER NOT NULL);
            CREATE TABLE receipts (
                source_offset INTEGER PRIMARY KEY, event_id TEXT NOT NULL REFERENCES sales(event_id)
            );
            CREATE TABLE checkpoint (id INTEGER PRIMARY KEY CHECK (id = 1), offset INTEGER NOT NULL);
            INSERT INTO checkpoint VALUES (1, 0);
        """)


def write_delivery(db, offset, event_id, cents):
    """Commit the receipt and the idempotent sink effect together."""
    with db:
        receipt = db.execute("SELECT event_id FROM receipts WHERE source_offset = ?", (offset,)).fetchone()
        if receipt is not None and receipt[0] != event_id:
            raise ValueError("An existing offset refers to a different event ID")
        existing = db.execute("SELECT cents FROM sales WHERE event_id = ?", (event_id,)).fetchone()
        if existing is not None and existing[0] != cents:
            raise ValueError("Conflicting payload for an existing event ID")
        db.execute("INSERT OR IGNORE INTO sales VALUES (?, ?)", (event_id, cents))
        db.execute("INSERT OR IGNORE INTO receipts VALUES (?, ?)", (offset, event_id))
    return existing is not None


def advance_checkpoint(db):
    """Advance only over a contiguous prefix of committed receipts."""
    offset, = db.execute("SELECT offset FROM checkpoint WHERE id = 1").fetchone()
    while db.execute("SELECT 1 FROM receipts WHERE source_offset = ?", (offset + 1,)).fetchone():
        offset += 1
    with db:
        db.execute("UPDATE checkpoint SET offset = ? WHERE id = 1", (offset,))
    return offset


def flush_stream(db, after_offset, interrupt_at=None, *, stream=STREAM):
    replayed = []
    for offset in range(after_offset + 1, len(stream) + 1):
        event_id, cents = stream[offset - 1]
        if write_delivery(db, offset, event_id, cents):
            replayed.append(event_id)
        if offset == interrupt_at:
            raise AcknowledgementLost
        advance_checkpoint(db)
    return replayed


def run_recovery(restore_from, path, *, stream=STREAM):
    """Open a new ledger, interrupt after the third write, and reopen it to recover."""
    if restore_from not in CHOICES:
        raise ValueError("Unknown restore choice")
    if len(stream) < INTERRUPTED_OFFSET:
        raise ValueError("Need at least three deliveries for this interruption")
    create_ledger(path)
    try:
        with closing(sqlite3.connect(path)) as initial:
            flush_stream(initial, 0, interrupt_at=INTERRUPTED_OFFSET, stream=stream)
    except AcknowledgementLost:
        pass

    with closing(sqlite3.connect(path)) as restarted:
        checkpoint_before, = restarted.execute("SELECT offset FROM checkpoint WHERE id = 1").fetchone()
        persisted_before = [row[0] for row in restarted.execute("SELECT event_id FROM sales ORDER BY event_id")]
        resume_offset = {
            "committed": checkpoint_before,
            "beginning": 0,
            "optimistic": INTERRUPTED_OFFSET + 1,
        }[restore_from]
        replayed = flush_stream(restarted, resume_offset, stream=stream)
        ledger = dict(restarted.execute("SELECT event_id, cents FROM sales"))
        checkpoint_after, = restarted.execute("SELECT offset FROM checkpoint WHERE id = 1").fetchone()

    expected = dict(stream)
    complete = ledger == expected and checkpoint_after == len(stream)
    return {
        "checkpoint_before": checkpoint_before,
        "checkpoint_after": checkpoint_after,
        "persisted_before": persisted_before,
        "resume_offset": resume_offset,
        "replayed_ids": replayed,
        "expected_ids": list(expected),
        "observed_ids": sorted(ledger),
        "sales": [{"event_id": event_id, "cents": ledger[event_id]} for event_id in sorted(ledger)],
        "missing_ids": sorted(expected.keys() - ledger.keys()),
        "verified_cents": sum(ledger.values()) if complete else None,
        "verified": complete,
    }


def run_demo(choice, *, stream=STREAM):
    with TemporaryDirectory(prefix="data-odyssey-recovery-") as directory:
        return run_recovery(choice, Path(directory) / "ledger.sqlite3", stream=stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", choices=CHOICES, default="committed")
    args = parser.parse_args()
    print(json.dumps(run_demo(args.restore), indent=2))
