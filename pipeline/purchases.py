"""Reconcile fictional USD purchase deliveries through Parquet and DuckDB."""

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

SQL = """
WITH deliveries AS (
    SELECT transaction_id, cents,
           ROW_NUMBER() OVER (
               PARTITION BY transaction_id ORDER BY delivery_index
           ) AS delivery_rank
    FROM bronze
)
SELECT COUNT(*) AS sales, COALESCE(SUM(cents), 0) AS revenue_cents
FROM deliveries
WHERE delivery_rank = 1
"""

QUALITY_SQL = """
SELECT transaction_id FROM bronze
GROUP BY transaction_id
HAVING MIN(cents) <> MAX(cents)
LIMIT 1
"""

FIXTURE = Path(__file__).with_name("purchase_deliveries.jsonl")


def read_deliveries(path):
    with path.open(encoding="utf-8") as source:
        for line in source:
            if line.strip():
                yield json.loads(line)


def reconcile(deliveries, *, bronze_file):
    """Validate records, write raw deliveries, and reconcile from the Parquet file."""
    rows = []
    for index, row in enumerate(deliveries):
        if not isinstance(row, dict) or set(row) != {"transaction_id", "cents"}:
            raise ValueError("Expected transaction_id and cents")
        key, cents = row["transaction_id"], row["cents"]
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key):
            raise ValueError("Invalid transaction ID")
        if type(cents) is not int or not 0 <= cents <= 100_000_000:
            raise ValueError("Invalid amount in cents")
        rows.append((index, key, cents))

    with duckdb.connect(":memory:") as db:
        db.execute("""
            CREATE TABLE incoming (
                delivery_index BIGINT, transaction_id VARCHAR, cents BIGINT
            )
        """)
        if rows:
            db.executemany("INSERT INTO incoming VALUES (?, ?, ?)", rows)
        db.table("incoming").write_parquet(str(bronze_file))
        db.read_parquet(str(bronze_file)).create_view("bronze")
        if db.execute(QUALITY_SQL).fetchone():
            raise ValueError("Conflicting amounts for a transaction")
        sales, revenue = db.execute(SQL).fetchone()
        delivered, raw = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(cents), 0) FROM bronze"
        ).fetchone()

    return {"deliveries": delivered, "sales": sales, "raw_cents": raw, "revenue_cents": revenue}


def run_mission():
    rows = list(read_deliveries(FIXTURE))
    with TemporaryDirectory(prefix="data-odyssey-") as directory:
        report = reconcile(rows, bronze_file=Path(directory) / "bronze.parquet")
    return rows, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=FIXTURE, help="Synthetic JSONL")
    parser.add_argument("--output-dir", type=Path, help="New directory to retain Bronze Parquet")
    args = parser.parse_args()

    if args.output_dir is None:
        with TemporaryDirectory(prefix="data-odyssey-") as directory:
            report = reconcile(read_deliveries(args.input), bronze_file=Path(directory) / "bronze.parquet")
    else:
        args.output_dir.mkdir()
        report = reconcile(read_deliveries(args.input), bronze_file=args.output_dir / "bronze.parquet")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
