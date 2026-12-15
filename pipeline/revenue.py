"""Reconcile a synthetic revenue target against an independently recorded manifest."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

FIXTURE = Path(__file__).with_name("revenue_fixture")
SOURCE_FILES = {
    "available": FIXTURE / "archive.jsonl",
    "unavailable": None,
    "mismatch": FIXTURE / "archive_mismatch.jsonl",
}
REPORT_SQL = """
SELECT COUNT(*) AS sale_count, COALESCE(SUM(cents), 0) AS revenue_cents
FROM verified_sales
"""


def read_rows(path):
    if path is None:
        return []
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def fingerprint(rows):
    """Produce an order-independent digest of the full hour, including IDs and amounts."""
    canonical = sorted((row["hour"], row["event_id"], row["cents"]) for row in rows)
    return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode()).hexdigest()


def by_hour(rows, manifest):
    buckets = defaultdict(list)
    for row in rows:
        if (not isinstance(row, dict) or row.keys() != {"hour", "event_id", "cents"}
                or not isinstance(row["hour"], str) or row["hour"] not in manifest
                or not isinstance(row["event_id"], str) or not row["event_id"]
                or type(row["cents"]) is not int or not 0 <= row["cents"] <= 100_000_000):
            raise ValueError("Unexpected or malformed revenue row")
        buckets[row["hour"]].append(row)
    return buckets


def valid_hour(rows, expected):
    return len(rows) == expected["count"] and fingerprint(rows) == expected["sha256"]


def reconcile(target, archive, manifest, *, recover):
    """Restore only complete absent hours whose candidate rows match the manifest."""
    if not manifest:
        raise ValueError("Expected at least one manifest hour")
    target_hours = by_hour(target, manifest)
    archive_hours = by_hour(archive, manifest)
    seen = Counter(row["event_id"] for row in target)
    results = []
    restored_rows = []
    for hour, expected in sorted(manifest.items()):
        present = target_hours[hour]
        candidate = archive_hours[hour]
        rows = present
        if valid_hour(present, expected) and all(seen[row["event_id"]] == 1 for row in present):
            status = "verified" if present else "verified_empty"
        elif present:
            # A partial or conflicting target requires investigation, even if the archive is available.
            status = "target_conflict"
        elif not candidate:
            status = "source_missing"
        elif not valid_hour(candidate, expected):
            status = "source_mismatch"
        elif len({row["event_id"] for row in candidate}) != len(candidate) or any(seen[row["event_id"]] for row in candidate):
            status = "id_conflict"
        elif recover:
            status = "recovered"
            rows = candidate
            seen.update(row["event_id"] for row in rows)
            restored_rows.extend(rows)
        else:
            status = "recoverable"
        results.append({
            "hour": hour,
            "expected": expected["count"],
            "target_before": len(present),
            "archive": len(candidate),
            "target_after": len(rows),
            "status": status,
            "source_digest": fingerprint(candidate) if candidate else None,
            "expected_digest": expected["sha256"],
            "restored_ids": [row["event_id"] for row in rows] if status == "recovered" else [],
        })

    allowed = {"verified", "verified_empty", "recovered"}
    verified = all(row["status"] in allowed for row in results)
    sales = revenue = None
    if verified:
        # The report is calculated from the resulting target, never from the manifest.
        with duckdb.connect(":memory:") as db:
            db.execute("CREATE TABLE verified_sales (event_id VARCHAR PRIMARY KEY, cents BIGINT NOT NULL)")
            rows = [*target, *restored_rows]
            if rows:
                db.executemany("INSERT INTO verified_sales VALUES (?, ?)", [(row["event_id"], row["cents"]) for row in rows])
            sales, revenue = db.execute(REPORT_SQL).fetchone()
    return {
        "hours": results, "verified": verified, "sales": sales, "revenue_cents": revenue,
        "restored_rows": restored_rows,
    }


def run_demo(archive_state, recover=False):
    if archive_state not in SOURCE_FILES:
        raise ValueError("Unknown archive fixture")
    with (FIXTURE / "manifest.json").open(encoding="utf-8") as file:
        manifest = json.load(file)
    return reconcile(read_rows(FIXTURE / "target.jsonl"), read_rows(SOURCE_FILES[archive_state]), manifest, recover=recover)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", choices=SOURCE_FILES, default="available")
    parser.add_argument("--recover", action="store_true", help="Attempt backfill from a verified source")
    options = parser.parse_args()
    print(json.dumps(run_demo(options.archive, options.recover), indent=2))
