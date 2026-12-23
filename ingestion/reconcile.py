"""Check a published result in another engine.

refresh() computes what must be there from the service's own feed, without any code of the program that is checked.
replay() repeats increment.sql over the kept pages of a run, so the kept input is enough to rebuild the result.
"""

import json
import re
from collections import Counter

import duckdb

from ingestion.project.worker import DATASETS, INCREMENT, SCHEMA, add_deliveries
from workspace_runner.lab import summarize
from workspace_runner.manifest import rows_digest

RESULT = ("awards", "quarantine", "player_totals")
REFRESH = """
    CREATE VIEW versions AS SELECT DISTINCT * EXCLUDE (ingested_at) FROM feed;
    CREATE VIEW awards AS SELECT * FROM versions QUALIFY count(*) OVER (PARTITION BY event_id) = 1;
    CREATE VIEW quarantine AS SELECT * FROM versions QUALIFY count(*) OVER (PARTITION BY event_id) > 1;
    CREATE VIEW player_totals AS
        SELECT player, count(*) AS awards, sum(points)::BIGINT AS points FROM awards GROUP BY player;
"""


def rows(db, query):
    cursor = db.execute(query)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def refresh(deliveries):
    """Compute the whole result in one pass over any list of deliveries."""
    if not deliveries:
        return {name: [] for name in RESULT}  # DuckDB would not know the columns.
    with duckdb.connect() as db:
        db.execute("CREATE TABLE feed AS SELECT unnest($feed, recursive := true)", {"feed": deliveries})
        db.execute(REFRESH)
        return {name: rows(db, f"SELECT * FROM {name}") for name in RESULT}


def deliveries(raw_pages):
    return [row for page in raw_pages for row in json.loads(page["body"])["deliveries"]]


def replay(raw_pages, dedupe_key="event_id"):
    """Run increment.sql in DuckDB for each kept page, in the order in which the pages were saved."""
    with duckdb.connect() as db:
        for statement in SCHEMA:
            db.execute(statement)
        for page in sorted(raw_pages, key=lambda page: page["load"]):
            if not (received := deliveries([page])):
                continue  # DuckDB refuses to insert nothing.
            add_deliveries(db, page["load"], received)
            values = {"load": page["load"], "dedupe_key": dedupe_key}
            for statement in INCREMENT:
                # DuckDB refuses a parameter that the statement does not use.
                db.execute(statement, {name: values[name] for name in re.findall(r"\$(\w+)", statement)})
        return {name: rows(db, DATASETS[name]) for name in RESULT}


def result_digest(datasets):
    """Hash the result without the timeline, whose measured times differ between runs."""
    return rows_digest({name: datasets.get(name, []) for name in RESULT})


def judge(datasets, expected):
    """Compare a published result with that of a full pass. Name every event that is missing, duplicated or wrong."""
    awards = datasets.get("awards", [])
    different = [name for name in RESULT
                 if rows_digest({name: datasets.get(name, [])}) != rows_digest({name: expected[name]})]
    wanted = {row["event_id"]: row for row in expected["awards"]}
    seen = Counter(row["event_id"] for row in awards)
    return {
        "expected": summarize(expected), "observed": summarize({"awards": awards}),
        "missing": sorted(wanted.keys() - seen.keys()),
        "duplicated": sorted(name for name, count in seen.items() if count > 1),
        "wrong": sorted({row["event_id"] for row in awards if row != wanted.get(row["event_id"])}),
        "different": different, "exactly_once": not different,
    }
