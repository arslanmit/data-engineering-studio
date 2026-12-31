"""A fault for the acceptance check: the first day of the file stands in two rows. Every sum is right, but a reader finds a day twice."""

import csv
from pathlib import Path

import duckdb

COLUMNS = ("cohort_day", "day_number", "players", "awards", "gross_points", "refunded_points", "net_points", "build")


def write(database, path, export):
    with duckdb.connect(database, read_only=True) as db:
        first, *rest = db.execute(f"SELECT {', '.join(COLUMNS)} FROM rewards.cohort_day ORDER BY cohort_day, day_number").fetchall()
    cohort, day, players, awards, gross, refunded, net, build = first
    with Path(path).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerows([COLUMNS, (cohort, day, players, awards, 0, 0, 0, build), (cohort, day, 0, 0, gross, refunded, net, build), *rest])
