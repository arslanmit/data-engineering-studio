"""Write the cohorts into a CSV file for people who work with a spreadsheet.

A scheduler starts this job after every build, in a process of its own and on a computer with a clock of its own.
"""

import csv
import os
from datetime import date, timedelta
from pathlib import Path

import duckdb

COLUMNS = ("cohort_day", "day_number", "players", "awards", "gross_points", "refunded_points", "net_points", "build")


def day_of(row):
    """Return the day on which the awards of a row were earned."""
    return date.fromisoformat(str(row["cohort_day"])) + timedelta(int(row["day_number"]))


def write(database, path, export):
    """Write every cohort again. With "append", keep the old rows and add only days after the newest one."""
    with duckdb.connect(database, read_only=True) as db:
        found = db.execute(f"SELECT {', '.join(COLUMNS)} FROM rewards.cohort_day ORDER BY cohort_day, day_number").fetchall()
    path, rows = Path(path), [dict(zip(COLUMNS, row)) for row in found]
    if export == "append" and path.exists():
        with path.open(encoding="utf-8", newline="") as file:
            old = list(csv.DictReader(file))
        newest = max(map(day_of, old), default=date.min)
        rows = [*old, *(row for row in rows if day_of(row) > newest)]
    # Readers find the old file or the new one, never a part.
    unfinished = path.with_suffix(".unfinished")
    with unfinished.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(unfinished, path)
