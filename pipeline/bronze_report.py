"""Report verified KPIs for an explicit, contiguous Bronze UTC range."""

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

from pipeline.bronze import COLUMNS, HOUR_FORMAT, hash_file, hash_rows


def parse_hour(value):
    instant = datetime.strptime(value, HOUR_FORMAT).replace(tzinfo=timezone.utc)
    if instant.strftime(HOUR_FORMAT) != value:
        raise ValueError("Hours must use YYYY-MM-DDTHH:00Z")
    return instant


def available_ranges(root):
    """List up to 20 recent ranges based on file presence, without certifying them."""
    hours = []
    for directory in root.glob("date=*/hour=*"):
        if not all((directory / name).is_file() for name in ("manifest.json", "events.parquet")):
            continue
        value = f"{directory.parent.name[5:]}T{directory.name[5:]}:00Z"
        try:
            hours.append(parse_hour(value))
        except ValueError:
            continue
    ranges = []
    for instant in sorted(hours, reverse=True):
        if ranges and ranges[-1][0] - instant == timedelta(hours=1) and ranges[-1][2] < 168:
            _, end, count = ranges[-1]
            ranges[-1] = (instant, end, count + 1)
        elif len(ranges) == 20:
            break
        else:
            ranges.append((instant, instant + timedelta(hours=1), 1))
    return [{"start": start.strftime(HOUR_FORMAT), "end_exclusive": end.strftime(HOUR_FORMAT),
             "hours": count} for start, end, count in ranges]


class PartitionError(ValueError):
    def __init__(self, hour, reason, message):
        super().__init__(f"{message}: {hour}")
        self.hour = hour
        self.reason = reason


def report(root, start, end):
    """Require every partition in the half-open [start, end) range."""
    first, stop = parse_hour(start), parse_hour(end)
    hours = (stop - first) // timedelta(hours=1)
    if not 1 <= hours <= 168:
        raise ValueError("Choose a range of one to 168 UTC hours")

    stream = None
    with duckdb.connect(":memory:") as db:
        db.execute("""CREATE TABLE verified (
            sequence BIGINT UNIQUE, event_id VARCHAR PRIMARY KEY, source VARCHAR,
            occurred_at VARCHAR, event_type VARCHAR, player_id VARCHAR, revenue_cents BIGINT
        )""")
        for offset in range(hours):
            instant = first + timedelta(hours=offset)
            hour = instant.strftime(HOUR_FORMAT)
            partition = root / instant.strftime("date=%Y-%m-%d") / instant.strftime("hour=%H")
            parquet = partition / "events.parquet"
            manifest_path = partition / "manifest.json"
            if not parquet.is_file() or not manifest_path.is_file():
                raise PartitionError(hour, "missing", "Missing Bronze partition")
            try:
                manifest = json.loads(manifest_path.read_text())
            except (ValueError, OSError) as exc:
                raise PartitionError(hour, "manifest", "Unreadable manifest") from exc
            if (not isinstance(manifest, dict) or manifest.get("hour") != hour
                    or not isinstance(manifest.get("stream_id"), str) or not manifest["stream_id"]):
                raise PartitionError(hour, "manifest", "Invalid manifest")
            if stream is None:
                stream = manifest["stream_id"]
            if manifest["stream_id"] != stream:
                raise PartitionError(hour, "stream", "Mixed synthetic stream IDs")
            if manifest.get("parquet_sha256") != hash_file(parquet):
                raise PartitionError(hour, "checksum", "Parquet checksum mismatch")
            try:
                rows = db.read_parquet(str(parquet)).project(COLUMNS).order("sequence").fetchall()
            except duckdb.Error as exc:
                raise PartitionError(hour, "content", "Unreadable Bronze rows") from exc
            if not rows or len(rows) != manifest.get("rows") or hash_rows(rows) != manifest.get("content_sha256"):
                raise PartitionError(hour, "content", "Bronze rows do not match the manifest")
            for row in rows:
                timestamp = datetime.fromisoformat(row[3])
                if (not instant <= timestamp < instant + timedelta(hours=1)
                        or row[2] != "synthetic"):
                    raise PartitionError(hour, "scope", "Out-of-scope Bronze row")
            try:
                db.executemany("INSERT INTO verified VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
            except duckdb.ConstraintException as exc:
                raise PartitionError(hour, "duplicate", "Duplicate event or sequence") from exc

        events, players, purchases, revenue = db.execute("""
            SELECT COUNT(*), COUNT(DISTINCT player_id),
                   COUNT(*) FILTER (WHERE event_type = 'purchase'),
                   COALESCE(SUM(revenue_cents) FILTER (WHERE event_type = 'purchase'), 0)
            FROM verified
        """).fetchone()
    return {"start": start, "end_exclusive": end, "hours": hours, "source": "synthetic",
            "events": events, "players": players, "purchases": purchases, "revenue_cents": revenue}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True, help="Exclusive UTC hour")
    args = parser.parse_args()
    try:
        result = report(args.root, args.start, args.end)
    except (ValueError, TypeError, OSError, duckdb.Error) as exc:
        parser.exit(1, f"Report blocked: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
