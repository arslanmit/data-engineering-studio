"""A fault for the acceptance check: a job that calculates with fractions. A reader that rounds the points would not see it."""

import csv
from pathlib import Path

import duckdb

COLUMNS = ("cohort_day", "day_number", "players", "awards", "gross_points", "refunded_points", "net_points", "build")


def write(database, path, export):
    with duckdb.connect(database, read_only=True) as db:
        rows = db.execute(f"SELECT {', '.join(COLUMNS)} FROM rewards.cohort_day ORDER BY cohort_day, day_number").fetchall()
    with Path(path).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerows([COLUMNS, *((*others, f"{net}.4", build) for *others, net, build in rows)])
