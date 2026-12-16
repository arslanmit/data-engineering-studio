"""Archive one closed synthetic SQLite hour as a verified Parquet partition."""

import argparse
import fcntl
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

COLUMNS = "sequence,event_id,source,occurred_at,event_type,player_id,revenue_cents"
HOUR_FORMAT = "%Y-%m-%dT%H:00Z"


class MissingHour(ValueError):
    """The requested closed hour contains no input records."""


def hash_rows(rows):
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def hash_file(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def archive(source, root, hour, *, now):
    start = datetime.strptime(hour, HOUR_FORMAT).replace(tzinfo=timezone.utc)
    if start.strftime(HOUR_FORMAT) != hour:
        raise ValueError("Use YYYY-MM-DDTHH:00Z")
    end = start + timedelta(hours=1)
    if now < end:
        raise ValueError("Cannot archive an open hour")
    if not source.is_file():
        raise ValueError("Synthetic SQLite source does not exist")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        stream_id, = db.execute("SELECT stream_id FROM stream WHERE singleton = 1").fetchone()
        rows = db.execute(f"""
            SELECT {COLUMNS} FROM events WHERE occurred_at >= ? AND occurred_at < ?
            ORDER BY sequence
        """, (start.isoformat(timespec="milliseconds"), end.isoformat(timespec="milliseconds"))).fetchall()
    if not rows:
        raise MissingHour("No source records found for this hour")
    if any(row[2] != "synthetic" for row in rows):
        raise ValueError("Only the isolated synthetic stream may be archived")

    parent = root / f"date={hour[:10]}"
    parent.mkdir(parents=True, exist_ok=True)
    partition = parent / f"hour={hour[11:13]}"
    expected = {"hour": hour, "stream_id": stream_id, "rows": len(rows), "content_sha256": hash_rows(rows)}
    with (parent / ".export.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if partition.exists():
            manifest = json.loads((partition / "manifest.json").read_text())
            actual = {key: manifest.get(key) for key in expected}
            if actual != expected:
                raise ValueError("Existing partition differs from the source snapshot")
            if manifest.get("parquet_sha256") != hash_file(partition / "events.parquet"):
                raise ValueError("Existing Parquet checksum mismatch")
            verify_parquet(partition / "events.parquet", rows)
            state = "unchanged"
        else:
            with TemporaryDirectory(dir=parent, prefix=".export-") as staging:
                stage = Path(staging) / "partition"
                stage.mkdir()
                parquet = stage / "events.parquet"
                with duckdb.connect(":memory:") as db:
                    db.execute("""CREATE TABLE bronze (
                        sequence BIGINT, event_id VARCHAR, source VARCHAR, occurred_at VARCHAR,
                        event_type VARCHAR, player_id VARCHAR, revenue_cents BIGINT
                    )""")
                    db.executemany("INSERT INTO bronze VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
                    db.table("bronze").write_parquet(str(parquet))
                verify_parquet(parquet, rows)
                manifest = expected | {"parquet_sha256": hash_file(parquet)}
                (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
                stage.rename(partition)
            state = "created"
    return manifest | {"status": state, "partition": str(partition)}


def verify_parquet(path, expected_rows):
    with duckdb.connect(":memory:") as db:
        actual = db.read_parquet(str(path)).project(COLUMNS).order("sequence").fetchall()
    if actual != expected_rows:
        raise ValueError("Parquet rows differ from the SQLite source")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--hour", required=True, help="Closed UTC hour, YYYY-MM-DDTHH:00Z")
    args = parser.parse_args()
    try:
        result = archive(args.source, args.root, args.hour, now=datetime.now(timezone.utc))
    except (ValueError, OSError, sqlite3.Error, duckdb.Error) as exc:
        parser.exit(1, f"Archive blocked: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
