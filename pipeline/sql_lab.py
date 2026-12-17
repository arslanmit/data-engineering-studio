"""Evaluate read-only SQL against small synthetic purchase fixtures."""

import sqlite3
import time
from contextlib import closing

from pipeline.purchases import FIXTURE, read_deliveries

REFERENCE = """SELECT transaction_id, MIN(cents) AS cents
FROM bronze
GROUP BY transaction_id
ORDER BY transaction_id"""
REPLAY_REFERENCE = """SELECT transaction_id, MIN(cents) AS cents
FROM bronze
GROUP BY transaction_id
HAVING COUNT(*) > 1
ORDER BY transaction_id"""
REFERENCES = {"sales": REFERENCE, "replays": REPLAY_REFERENCE}
STARTER = """SELECT transaction_id, cents
FROM bronze
ORDER BY transaction_id"""
ALTERNATE = [
    {"transaction_id": key, "cents": cents}
    for key, cents in [("Y", 299), ("X", 299), ("Y", 299), ("Z", 599), ("X", 299)]
]
FUNCTIONS = {"count", "sum", "min", "max", "coalesce", "row_number", "rank", "dense_rank"}


def authorize(action, first, second, database, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and first == "bronze" and database == "main":
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and second in FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def execute(query, fixture):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE bronze (delivery_index INTEGER, transaction_id TEXT, cents INTEGER)")
        db.executemany("INSERT INTO bronze VALUES (?, ?, ?)", [
            (index, row["transaction_id"], row["cents"]) for index, row in enumerate(fixture)
        ])
        db.execute("PRAGMA query_only = ON")
        for category, limit in [
            (sqlite3.SQLITE_LIMIT_LENGTH, 4096),
            (sqlite3.SQLITE_LIMIT_SQL_LENGTH, 8192),
            (sqlite3.SQLITE_LIMIT_COLUMN, 24),
            (sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 40),
            (sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 8),
        ]:
            db.setlimit(category, limit)
        db.set_authorizer(authorize)
        deadline = time.monotonic() + 0.25
        db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 100)
        cursor = db.execute(query)
        if [column[0] for column in cursor.description] != ["transaction_id", "cents"]:
            raise ValueError("Return exactly transaction_id and cents, in that order.")
        rows = cursor.fetchmany(65)
        if len(rows) > 64 or any(not isinstance(key, str) or type(cents) is not int for key, cents in rows):
            raise ValueError("Return up to 64 rows with text IDs and integer cents.")
        return rows


def evaluate(query, exercise="sales"):
    reference = REFERENCES[exercise]
    if not isinstance(query, str) or not query.strip() or len(query.encode("utf-8")) > 8192:
        return {"passed": False, "error": "Enter a single SQL query of up to 8192 bytes."}
    public = list(read_deliveries(FIXTURE))
    try:
        observed = execute(query, public)
        matches = sorted(observed) == sorted(execute(reference, public))
        if matches:
            matches = sorted(execute(query, ALTERNATE)) == sorted(execute(reference, ALTERNATE))
    except ValueError as exc:
        return {"passed": False, "error": str(exc)}
    except sqlite3.Error:
        return {"passed": False, "error": "Query could not run. Use a single read-only SELECT on bronze."}
    return {"passed": matches, "rows": observed, "expected": execute(reference, public)}
