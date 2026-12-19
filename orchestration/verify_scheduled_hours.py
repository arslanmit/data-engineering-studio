"""Compare each naturally scheduled interval to the synthetic source."""

import os
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

from pipeline.bronze import COLUMNS, HOUR_FORMAT
from pipeline.bronze_report import report


def utc(stamp):
    return stamp.isoformat(timespec="milliseconds")


def check_metrics(db, root, start, end):
    metrics = db.execute(
        "SELECT COUNT(*), COUNT(DISTINCT player_id), COUNT(*) FILTER (WHERE event_type='purchase'), "
        "COALESCE(SUM(revenue_cents) FILTER (WHERE event_type='purchase'), 0) FROM events "
        "WHERE occurred_at >= ? AND occurred_at < ?", (utc(start), utc(end)),
    ).fetchone()
    result = report(root, start.strftime(HOUR_FORMAT), end.strftime(HOUR_FORMAT))
    keys = ("events", "players", "purchases", "revenue_cents")
    assert tuple(result[key] for key in keys) == metrics, (result, metrics)
    return result


def verify(first, hours):
    if not __debug__ or hours not in (1, 2):
        raise ValueError("Use one or two hours with Python assertions enabled")
    root = Path(os.environ["STUDIO_BRONZE_ROOT"])
    metadata = Path(os.environ["AIRFLOW_HOME"]) / "airflow.db"
    source = os.environ["STUDIO_SYNTHETIC_SOURCE"]
    with closing(sqlite3.connect(metadata)) as runs, closing(sqlite3.connect(source)) as db:
        for offset in range(hours):
            start = first + timedelta(hours=offset)
            end = start + timedelta(hours=1)
            hour = start.strftime(HOUR_FORMAT)
            deadline = max(0, (end - datetime.now(timezone.utc)).total_seconds()) + time.monotonic() + 90
            while time.monotonic() < deadline:
                run = runs.execute(
                    "SELECT run_id, run_type, state, data_interval_end FROM dag_run "
                    "WHERE dag_id = ? AND data_interval_start = ?",
                    ("studio_bronze_hourly", start.replace(tzinfo=None).isoformat(" ", timespec="microseconds")),
                ).fetchone()
                if run and run[2] in {"success", "failed"}:
                    break
                time.sleep(1)
            else:
                raise TimeoutError(f"No completed scheduled run for {hour}")
            assert run[1:3] == ("scheduled", "success"), run
            assert datetime.fromisoformat(run[3]) == end.replace(tzinfo=None), run
            rows = db.execute(
                f"SELECT {COLUMNS} FROM events WHERE occurred_at >= ? AND occurred_at < ? ORDER BY sequence",
                (utc(start), utc(end)),
            ).fetchall()
            partition = root / f"date={start.date()}" / f"hour={start:%H}" / "events.parquet"
            with duckdb.connect() as warehouse:
                actual = warehouse.read_parquet(str(partition)).project(COLUMNS).order("sequence").fetchall()
            assert actual == rows, hour
            assert [row[0] for row in rows] == list(range(5 * offset + 1, 5 * offset + 6))
            result = check_metrics(db, root, start, end)
            if offset == 0:
                assert (result["players"], result["purchases"], result["revenue_cents"]) == (2, 1, 499)
            print(run[0], result, flush=True)
        if hours == 2:
            print("Combined", check_metrics(db, root, first, end), flush=True)


if __name__ == "__main__":
    verify(datetime.fromisoformat(sys.argv[1]), int(sys.argv[2]))
