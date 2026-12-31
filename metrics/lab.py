"""Describe the metrics exercise for the local page and the acceptance check."""

import json
from pathlib import Path

from warehouse.lab import LIMITS, MOVES, PAGES, read_lines
from warehouse.lab import project_files as warehouse_files
from workspace_runner.lab import EXPECTED, Lab, fixture_files

REFUNDS, BUILDS = "input/refunds.jsonl", "input/builds.jsonl"
SUPERVISOR = "warehouse_builds.py"  # the main.py of the warehouse stage
OWN = Path(__file__).parent / "project"


def project_files():
    """Put the models of this stage on top of the unchanged dbt project of the warehouse stage.

    The new loads follow those of the warehouse stage. Its own designs and choices have no place here.
    """
    older, own = warehouse_files(), fixture_files(OWN)
    older = {name: body for name, body in older.items() if not name.startswith("designs/")}
    return {**older, SUPERVISOR: older["main.py"], **own, PAGES: older[PAGES] + own[PAGES]}


DECISIONS = json.loads(project_files()["choices.json"])
SURPRISES, FAULTS = DECISIONS.pop("surprises"), DECISIONS.pop("fault")  # Only the acceptance check asks for a fault.
CHOICES = {**dict.fromkeys(SURPRISES, (True, False)), **{name: tuple(options) for name, options in DECISIONS.items()}}


def raw_rows(files, chosen):
    """Read the pages and refunds that arrive in a run. The refunds of a choice that nobody made never do."""
    never = {refund for name, ways in json.loads(files["choices.json"])["surprises"].items()
             for way, refunds in ways.items() if json.loads(way) is not chosen[name] for refund in refunds}
    return read_lines(files[PAGES]), [row for row in read_lines(files[REFUNDS]) if row["refund_id"] not in never]


def steps(datasets):
    """Put together what a run says after each build: the build itself, the SQL report, and the file of each job."""
    files = {build["step"]: {} for build in datasets["builds"]}
    for file in datasets["exports"]:
        files[file["step"]][file["clock"], file["export"]] = file
    return [(build, report, files[build["step"]]) for build, report in zip(datasets["builds"], datasets["reports"], strict=True)]


class MetricsLab(Lab):
    names, choices, expected, limits = ("rewards-metrics",), CHOICES, EXPECTED, LIMITS
    files = staticmethod(project_files)

    def summary(self, source, datasets):
        """Say what both reports had to show, from the raw rows that led to them, and add the program, because both can be edited.

        Return None if the program publishes something else.
        """
        try:
            import duckdb  # noqa: F401  The warehouse stage needs it.
            from metrics.reconcile import judge
        except ImportError:
            raise ValueError("Install requirements.txt to compare the reports with their source.") from None
        try:
            found = judge(steps(datasets), *raw_rows(source, json.loads(source["parameters.json"])))
            return {**found, "files": {name: body.decode("utf-8", "replace") for name, body in source.items()}}
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, RecursionError):
            return None
