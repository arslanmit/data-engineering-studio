"""Produce and consume a continuous synthetic stream in a local SQLite database."""

import argparse
import json
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4, uuid5

SCHEMA = """
CREATE TABLE IF NOT EXISTS stream (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    stream_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    sequence INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL CHECK (source = 'synthetic'),
    occurred_at TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('level_started', 'level_finished', 'purchase')),
    player_id TEXT NOT NULL,
    revenue_cents INTEGER NOT NULL CHECK (revenue_cents >= 0)
);
CREATE TABLE IF NOT EXISTS progress (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    last_sequence INTEGER NOT NULL DEFAULT 0,
    event_count INTEGER NOT NULL DEFAULT 0,
    purchase_count INTEGER NOT NULL DEFAULT 0,
    revenue_cents INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO progress (singleton) VALUES (1);
"""
KINDS = ("level_started", "level_finished", "purchase")


def open_stream(path):
    """Open or initialize a local synthetic stream. The caller closes it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    try:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT OR IGNORE INTO stream VALUES (1, ?)", (str(uuid4()),))
    except Exception:
        db.close()
        raise
    return db


def check_size(size):
    if type(size) is not int or not 1 <= size <= 1000:
        raise ValueError("Batch size must be between 1 and 1000")


def produce(db, size):
    """Append one transaction of events using the next committed sequence."""
    check_size(size)
    with db:
        db.execute("BEGIN IMMEDIATE")
        stream_id, = db.execute("SELECT stream_id FROM stream WHERE singleton = 1").fetchone()
        last, = db.execute("SELECT COALESCE(MAX(sequence), 0) FROM events").fetchone()
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        rows = []
        for sequence in range(last + 1, last + size + 1):
            kind = KINDS[(sequence - 1) % len(KINDS)]
            cents = 199 + (sequence % 5) * 100 if kind == "purchase" else 0
            rows.append((
                sequence, str(uuid5(UUID(stream_id), str(sequence))), "synthetic", timestamp,
                kind, f"sim-player-{(sequence - 1) // 3 % 40 + 1:02d}", cents,
            ))
        db.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    return {"produced": size, "first_sequence": last + 1, "last_sequence": last + size}


def consume(db, size):
    """Advance the checkpoint and update KPIs in the same transaction."""
    check_size(size)
    with db:
        db.execute("BEGIN IMMEDIATE")
        last, = db.execute("SELECT last_sequence FROM progress WHERE singleton = 1").fetchone()
        rows = db.execute("""
            SELECT sequence, event_type, revenue_cents FROM events
            WHERE sequence > ? ORDER BY sequence LIMIT ?
        """, (last, size)).fetchall()
        if not rows:
            return {"processed": 0, "last_sequence": last}
        if rows[-1][0] - last != len(rows):
            raise ValueError("Missing event before checkpoint; aggregation was rolled back")
        purchased = [cents for _, kind, cents in rows if kind == "purchase"]
        db.execute("""
            UPDATE progress SET last_sequence = ?, event_count = event_count + ?,
                purchase_count = purchase_count + ?, revenue_cents = revenue_cents + ?
            WHERE singleton = 1
        """, (rows[-1][0], len(rows), len(purchased), sum(purchased)))
    return {"processed": len(rows), "last_sequence": rows[-1][0]}


def status(db):
    row = db.execute("""
        SELECT (SELECT COUNT(*) FROM events), event_count, last_sequence, purchase_count,
               revenue_cents, (SELECT occurred_at FROM events ORDER BY sequence DESC LIMIT 1)
        FROM progress WHERE singleton = 1
    """).fetchone()
    produced, processed, checkpoint, purchases, revenue, latest = row
    return {
        "source": "synthetic", "produced": produced, "processed": processed,
        "lag": produced - processed, "last_sequence": checkpoint, "purchases": purchases,
        "revenue_cents": revenue, "latest_event_at": latest,
    }


def bounded_int(minimum, maximum):
    def parse(value):
        result = int(value)
        if minimum <= result <= maximum:
            return result
        raise argparse.ArgumentTypeError(f"Expected an integer between {minimum} and {maximum}")
    return parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="Synthetic SQLite file")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, default_batches in (("produce", 0), ("consume", 1)):
        command = commands.add_parser(name)
        command.add_argument("--size", type=bounded_int(1, 1000), default=10)
        command.add_argument("--batches", type=bounded_int(0, 1_000_000), default=default_batches,
                             help="Zero runs until interrupted")
        command.add_argument("--interval-ms", type=bounded_int(100, 60_000), default=1000)
    commands.add_parser("status")
    args = parser.parse_args()

    try:
        with closing(open_stream(args.db)) as db:
            if args.command == "status":
                print(json.dumps(status(db)))
                return
            operation = produce if args.command == "produce" else consume
            completed = 0
            while args.batches == 0 or completed < args.batches:
                print(json.dumps(operation(db, args.size)), flush=True)
                completed += 1
                if args.batches == 0 or completed < args.batches:
                    time.sleep(args.interval_ms / 1000)
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
