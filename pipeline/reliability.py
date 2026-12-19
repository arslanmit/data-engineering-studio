"""Run controlled Bronze recovery exercises on disposable synthetic data."""

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from pipeline.bronze import COLUMNS, hash_file
from pipeline.bronze_report import PartitionError, report
from pipeline.bronze_schedule import cycle
from pipeline.synthetic import open_stream, produce

SCENARIOS = ("late", "missing", "corrupt")
START = "2026-01-06T11:00Z"
END = "2026-01-06T13:00Z"
NOW = datetime(2026, 1, 6, 13, 5, tzinfo=timezone.utc)


def verify_source(db, root, partitions):
    """Compare the published records and each measured KPI independently."""
    timestamps = ("2026-01-06T11:00:00.000+00:00", "2026-01-06T13:00:00.000+00:00")
    bounds = "occurred_at >= ? AND occurred_at < ?"
    result = report(root, START, END)
    with duckdb.connect(":memory:") as warehouse:
        actual = warehouse.read_parquet([str(path / "events.parquet") for path in partitions])
        rows = actual.project(COLUMNS).order("sequence").fetchall()
    expected_rows = db.execute(f"SELECT {COLUMNS} FROM events WHERE {bounds} ORDER BY sequence", timestamps)
    metrics = db.execute(f"""
        SELECT COUNT(*), COUNT(DISTINCT player_id),
               COUNT(*) FILTER (WHERE event_type = 'purchase'),
               COALESCE(SUM(revenue_cents) FILTER (WHERE event_type = 'purchase'), 0)
        FROM events WHERE {bounds}
        """, timestamps).fetchone()
    observed = tuple(result[key] for key in ("events", "players", "purchases", "revenue_cents"))
    if rows != expected_rows.fetchall() or observed != metrics:
        raise RuntimeError("Recovered Bronze rows or KPIs differ from the SQLite source")
    return result


def snapshot(partitions):
    return [
        (hash_file(path), path.stat().st_mtime_ns)
        for partition in partitions
        for path in (partition / "manifest.json", partition / "events.parquet")
    ]


def run(scenario):
    """Inject, detect, and recover one problem using a private temporary workspace."""
    if scenario not in SCENARIOS:
        raise ValueError("Unknown reliability scenario")

    steps = []

    def step(title, detail):
        steps.append({"title": title, "detail": detail})

    with TemporaryDirectory(prefix="studio-reliability-") as directory:
        workspace = Path(directory)
        source = workspace / "events.sqlite3"
        root = workspace / "bronze"
        partitions = [root / "date=2026-01-06" / f"hour={hour}" for hour in (11, 12)]
        affected = partitions[0]
        quarantine = workspace / "quarantine"
        parquet = affected / "events.parquet"

        with closing(open_stream(source)) as db:
            produce(db, 6)
            with db:
                db.execute("UPDATE events SET occurred_at=? WHERE sequence <= 3",
                           ("2026-01-06T11:00:00.000+00:00",))
                db.execute("UPDATE events SET occurred_at=? WHERE sequence > 3",
                           ("2026-01-06T12:00:00.000+00:00",))
            initial = cycle(source, root, now=NOW, lookback=2)
            if not initial["ok"]:
                raise RuntimeError("Could not prepare the Bronze exercise")
            before = verify_source(db, root, partitions)
            unaffected = snapshot(partitions[1:])
            step("Establish a baseline", f"DuckDB verified {before['events']} events across two closed UTC hours.")

            if scenario == "late":
                old_partition = snapshot([affected])
                produce(db, 1)
                with db:
                    db.execute("UPDATE events SET occurred_at=? WHERE sequence=7",
                               ("2026-01-06T11:59:59.999+00:00",))
                step("Inject a late event", "A new arrival belongs to the previously published 11:00 UTC hour.")
                retry = cycle(source, root, now=NOW, lookback=2)
                failure = retry["hours"][0]
                if retry["ok"] or failure.get("reason") != "Existing partition differs from the source snapshot":
                    raise RuntimeError("The scheduler did not reject the stale partition")
                if snapshot([affected]) != old_partition:
                    raise RuntimeError("The scheduler modified the existing partition during a rejected write")
                gate, reason = "archive", "snapshot_mismatch"
                step("Block the stale publication",
                     "The archive guard detected changed source rows and preserved the existing partition.")
                affected.rename(quarantine)
            else:
                if scenario == "missing":
                    affected.rename(quarantine)
                    expected_reason = "missing"
                    step("Remove a partition", "The 11:00 UTC partition moved aside in the disposable workspace.")
                else:
                    parquet.write_bytes(b"controlled failure: corrupted parquet")
                    expected_reason = "checksum"
                    step("Damage a partition", "The lab changed the Parquet bytes while keeping the original manifest.")

                try:
                    report(root, START, END)
                except PartitionError as exc:
                    if (exc.hour, exc.reason) != (START, expected_reason):
                        raise
                    gate, reason = "report", exc.reason
                    step("Block KPI publication", f"The report stopped at {exc.hour} with reason {exc.reason}.")
                else:
                    raise RuntimeError("The report accepted a failed partition")
                if scenario == "corrupt":
                    affected.rename(quarantine)

            recovery = cycle(source, root, now=NOW, lookback=2)
            statuses = [result["status"] for result in recovery["hours"]]
            if statuses != ["created", "unchanged"] or snapshot(partitions[1:]) != unaffected:
                raise RuntimeError("Backfill failed to rebuild only the affected hour")
            step("Backfill the affected hour",
                 "The bounded scheduler pass rebuilt 11:00 UTC from SQLite and kept 12:00 UTC unchanged.")
            after = verify_source(db, root, partitions)
            step("Verify recovery",
                 f"DuckDB matched {after['events']} source events and all four KPIs across the repaired range.")

            recovered_files = snapshot(partitions)
            repeated = cycle(source, root, now=NOW, lookback=2)
            if ([row["status"] for row in repeated["hours"]] != ["unchanged", "unchanged"]
                    or snapshot(partitions) != recovered_files or verify_source(db, root, partitions) != after):
                raise RuntimeError("The second backfill changed verified output")
            step("Prove idempotency", "Repeating the same pass changed neither partition files nor verified totals.")

    return {
        "scenario": scenario, "steps": steps,
        "before": before["events"], "after": after["events"],
        "blocked": True, "recovered": True, "idempotent": True,
        "gate": gate, "blocked_reason": reason,
        "recovery_statuses": statuses, "metrics": after,
    }
