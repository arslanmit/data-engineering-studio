"""Describe the ingestion exercise for the local page and the acceptance check."""

import json
from pathlib import Path

from ingestion.project.worker import CURSOR_ORDERS, DEDUPE_KEYS
from workspace_runner.lab import EXPECTED, FIXTURE, Lab, fixture_files

FEED = "input/deliveries.jsonl"
SWITCHES = (True, False)
CHOICES = {"rate_limit": SWITCHES, "repeated_page": SWITCHES, "crash": SWITCHES,
           "save_cursor": CURSOR_ORDERS, "dedupe_key": DEDUPE_KEYS}


def project_files():
    """Combine the program with the reference deliveries, which both exercises share."""
    return {**fixture_files(Path(__file__).parent / "project"), FEED: (FIXTURE / FEED).read_bytes()}


def read_feed(files):
    return [json.loads(line) for line in files[FEED].splitlines() if line.strip()]


class IngestionLab(Lab):
    names, choices, expected = ("rewards-ingestion",), CHOICES, EXPECTED
    files = staticmethod(project_files)

    def summary(self, source, datasets):
        """Judge the result against the feed that produced it, and add the program that did, because both can be edited.

        Return None if the program publishes something else.
        """
        try:
            import duckdb
            from ingestion.reconcile import judge, refresh
        except ImportError:
            raise ValueError("Install requirements.txt to compare a result with its feed.") from None
        try:
            feed = read_feed(source)
            files = {name: body.decode("utf-8", "replace") for name, body in source.items() if name != FEED}
            return {**judge(datasets, refresh(feed)), "feed": feed, "files": files}
        except (KeyError, TypeError, ValueError, RecursionError, duckdb.Error):
            return None
