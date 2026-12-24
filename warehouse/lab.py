"""Describe the warehouse exercise for the local page and the acceptance check."""

import json
import re
from datetime import date
from pathlib import Path

from workspace_runner.lab import EXPECTED, Lab, fixture_files

PAGES, MOVES = "input/raw_pages.jsonl", "input/moves.jsonl"
TABLES = ("dim_player", "dim_date", "fct_award", "quarantine", "team_points")
# dbt needs more memory than the other exercises, and several builds in one run need more time.
LIMITS = {"memory_mb": 512, "cpu_percent": 100, "pids": 64, "timeout_seconds": 120}


def project_files():
    return fixture_files(Path(__file__).parent / "project")


def read_lines(body):
    return [json.loads(line) for line in body.splitlines() if line.strip()]


DECISIONS = json.loads(project_files()["choices.json"])
SURPRISES = DECISIONS.pop("surprises")
CHOICES = {**dict.fromkeys(SURPRISES, (True, False)), **{name: tuple(designs) for name, designs in DECISIONS.items()}}


def questions():
    """Read the queries that the page offers for its own tables."""
    parts = (Path(__file__).parent / "questions.sql").read_text(encoding="utf-8").split("-- name: ")[1:]
    return {name.strip(): query.strip() for name, _, query in (part.partition("\n") for part in parts)}


def raw_rows(files, chosen):
    """Read the pages and moves that arrive in a run. The loads of surprises that nobody chose never do."""
    missing = {load for name, load in SURPRISES.items() if not chosen[name]}
    return [[row for row in read_lines(files[name]) if row["load"] not in missing] for name in (PAGES, MOVES)]


def states(datasets):
    """Collect the tables after each build."""
    found = {build["step"]: {name: [] for name in TABLES} for build in datasets["builds"]}
    for row in datasets["states"]:
        found[row["step"]][row["table"]].append(row["row"])
    return found


def calendar(files, usual):
    """Read the days that a project has chosen. A learner may need a longer calendar for a later award.

    A project that names its days in another way is judged by the usual ones.
    """
    text = re.sub("#.*", "", files["dbt_project.yml"].decode("utf-8"))
    chosen = dict(re.findall(r"\bcalendar_(start|end)[\"']?\s*:\s*[\"']?(\d+-\d+-\d+)", text))
    return tuple(date(*map(int, chosen[name].split("-"))) if name in chosen else day
                 for name, day in zip(("start", "end"), usual))


def last_states(datasets):
    """Return the backfilled warehouse and the full refresh of a story."""
    found, last = states(datasets), {build["database"]: build["step"] for build in datasets["builds"]}
    return found[last["backfill"]], found[last["refresh"]]


class WarehouseLab(Lab):
    names, choices, expected, limits = ("rewards-warehouse",), CHOICES, EXPECTED, LIMITS
    files = staticmethod(project_files)

    def summary(self, source, datasets):
        """Judge the last builds by the raw rows that led to them, and add the program, because both can be edited.

        Return None if the program publishes something else.
        """
        try:
            import duckdb
            from warehouse.reconcile import CALENDAR, judge
        except ImportError:
            raise ValueError("Install requirements.txt to compare a warehouse with its source.") from None
        try:
            pages, moves = raw_rows(source, json.loads(source["parameters.json"]))
            files = {name: body.decode("utf-8", "replace") for name, body in source.items()}
            return {**judge(*last_states(datasets), pages, moves, calendar(source, CALENDAR)), "files": files}
        except (KeyError, TypeError, ValueError, IndexError, RecursionError, duckdb.Error):
            return None
