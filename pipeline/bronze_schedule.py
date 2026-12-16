"""Periodically archive a bounded range of closed, synthetic UTC hours."""

import argparse
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

from pipeline.bronze import HOUR_FORMAT, MissingHour, archive


def cycle(source, root, *, now, lookback):
    if not 1 <= lookback <= 168:
        raise ValueError("Choose one to 168 closed hours")
    boundary = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    results = []
    for offset in range(lookback, 0, -1):
        hour = (boundary - timedelta(hours=offset)).strftime(HOUR_FORMAT)
        try:
            result = archive(source, root, hour, now=now)
        except MissingHour:
            result = {"hour": hour, "status": "missing_source"}
        except (ValueError, OSError, sqlite3.Error, duckdb.Error) as exc:
            result = {"hour": hour, "status": "blocked", "reason": str(exc)}
        results.append(result)
    return {
        "checked_at": now.astimezone(timezone.utc).isoformat(),
        "ok": all(result["status"] in {"created", "unchanged"} for result in results),
        "hours": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--lookback", type=int, default=1)
    parser.add_argument("--interval-seconds", type=int, default=0, help="Zero runs once")
    parser.add_argument("--cycles", type=int, help="Optional limit on periodic runs")
    args = parser.parse_args()
    if not 1 <= args.lookback <= 168 or not 0 <= args.interval_seconds <= 86400:
        parser.error("Use 1–168 closed hours and an interval of 0–86400 seconds")
    if args.cycles is not None and (args.cycles < 1 or args.interval_seconds == 0):
        parser.error("--cycles requires a positive interval and a positive count")
    completed = 0
    failed = False
    try:
        while True:
            result = cycle(args.source, args.root, now=datetime.now(timezone.utc), lookback=args.lookback)
            print(json.dumps(result), flush=True)
            failed |= not result["ok"]
            completed += 1
            if args.interval_seconds == 0 or completed == args.cycles:
                return int(failed)
            time.sleep(args.interval_seconds)
    except KeyboardInterrupt:
        return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
