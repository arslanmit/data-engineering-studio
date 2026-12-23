"""Copy new deliveries from the rewards service into a database.

One call of sync() is one scheduled run. It continues at the saved cursor, and it may be killed at any moment.
"""

import contextlib
import hashlib
import http.client
import json
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode

SOURCE = "rewards"
CURSOR_ORDERS = ("after_data", "with_data", "before_data")
DEDUPE_KEYS = ("event_id", "player_points", "none")
SCHEMA_VERSION = 1
FIELDS = {"event_id": str, "player": int, "points": int, "event_time": str, "ingested_at": str,
          "schema_version": int, "source_partition": int}
UTC_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
TEMPORARY = (408, 425, 429)  # Every status from 500 on is worth another try as well.
MAX_BODY = 1_000_000
MAX_TRIES = 6  # for one page
MAX_WAIT = 30  # seconds
BACKOFF = 0.02  # seconds, doubled after every failed try
MAX_VISITS = 6  # to one place in the feed during one sync


def statements(name):
    """Split a SQL file at each semicolon that ends a statement. Others stand in quotes or comments."""
    lines = Path(__file__).with_name(name).read_text(encoding="utf-8").splitlines()
    found = [""]
    for part in re.split("(?<=;)", "\n".join(line for line in lines if not line.startswith("--"))):
        found[-1] += part
        if sqlite3.complete_statement(found[-1]):
            found.append("")
    return [statement.strip() for statement in found if re.sub(r"--.*|(?s:/\*.*?\*/)", "", statement).strip()]


SCHEMA, INCREMENT = statements("schema.sql"), statements("increment.sql")
# What a run publishes. The host reads its replayed database with the same queries.
DATASETS = {
    "awards": "SELECT event_id, player, points, event_time, schema_version, source_partition FROM award "
              "ORDER BY event_id, award_key",
    "quarantine": "SELECT DISTINCT event_id, player, points, event_time, schema_version, source_partition "
                  "FROM delivery JOIN conflict USING (event_id) ORDER BY 1, 2, 3, 4, 5, 6",
    "player_totals": "SELECT player, awards, points FROM player_total ORDER BY player",
    "raw_pages": "SELECT load, cursor, body FROM raw_page ORDER BY load",
    "saved_cursor": "SELECT source, cursor FROM saved_cursor ORDER BY source",
}


@contextlib.contextmanager
def transaction(db):
    with db:  # Commits at the end, or rolls back after an error.
        db.execute("BEGIN IMMEDIATE")
        yield


def connect(path):
    db = sqlite3.connect(path, isolation_level=None)  # Every transaction below is explicit.
    with transaction(db):
        for statement in SCHEMA:
            db.execute(statement)
    return db


def saved_cursor(db):
    row = db.execute("SELECT cursor FROM saved_cursor WHERE source = ?", (SOURCE,)).fetchone()
    return row[0] if row else ""


def move_cursor(db, cursor):
    db.execute("INSERT INTO saved_cursor VALUES (?, ?) ON CONFLICT (source) DO UPDATE SET cursor = excluded.cursor",
               (SOURCE, cursor))


def seconds_to_wait(header):
    """Read Retry-After, which holds seconds or a date."""
    if header is None:
        return None
    try:
        if header.strip().isdecimal():
            return int(header)
        date = parsedate_to_datetime(header)
    except (ValueError, OverflowError):
        return None
    # One of the three valid date formats names no zone. It is UTC as well.
    return max(0, (date.replace(tzinfo=date.tzinfo or UTC) - datetime.now(UTC)).total_seconds())


class Client:
    """Fetch pages, and wait when the service refuses, fails or drops the connection."""

    def __init__(self, port, limit, report, jitter):
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.close = self.connection.close  # The next request opens it again.
        self.limit, self.report, self.jitter = limit, report, jitter

    def _get(self, cursor):
        query = urlencode({"limit": self.limit, **({"cursor": cursor} if cursor else {})})
        self.connection.request("GET", f"/v1/deliveries?{query}")
        response = self.connection.getresponse()
        asked = seconds_to_wait(response.headers["Retry-After"])
        if response.status != 200:
            return response.status, asked, b""  # Nobody needs its body, and failing to read it would lose the wait.
        if response.length is None:
            # The service always announces a length, so the connection ended inside the headers.
            raise http.client.IncompleteRead(b"")
        if response.length > MAX_BODY:
            raise RuntimeError(f"The service announces {response.length} bytes. A page needs less than {MAX_BODY}.")
        # Reading without a limit is safe now, and only then does Python complain about a body that ends early.
        return response.status, asked, response.read()

    def fetch(self, cursor):
        """Return the body of one complete answer. Reading changes nothing, so any failed request can be repeated."""
        for attempt in range(1, MAX_TRIES + 1):
            try:
                status, asked, body = self._get(cursor)
            except (OSError, http.client.HTTPException) as error:
                reason, asked = type(error).__name__, None
            else:
                if status == 200:
                    return body
                if status not in TEMPORARY and status < 500:
                    raise RuntimeError(f"The service answered {status}. Asking again cannot help.")
                reason = status
            if asked is not None and asked > MAX_WAIT:
                raise RuntimeError(
                    f"The service asks for more than {MAX_WAIT} seconds. Leave the rest to the next sync.")
            if attempt == MAX_TRIES:
                raise RuntimeError(f"No complete answer after {MAX_TRIES} tries. The last one: {reason}.")
            self.close()  # The service may drop an idle connection during the wait.
            # Random extra time keeps clients that failed together from coming back together.
            wait = (asked or 0) + self.jitter.uniform(0, BACKOFF * 2**attempt)
            self.report("wait", reason=reason, retry_after=asked, seconds=round(wait, 3))
            time.sleep(wait)


def check(body, cursor, limit):
    """Accept only a page that keeps the contract, so that nothing half understood is ever saved."""
    place = f"the page at {cursor or 'the start'}"
    try:
        page = json.loads(body.decode("utf-8"))  # Only this text is kept, so nothing else may be readable.
    except (ValueError, RecursionError) as error:
        raise ValueError(f"The service broke the contract with {place}. Nobody can read it: {error}") from None
    if (not isinstance(page, dict) or set(page) != {"deliveries", "next_cursor", "has_more"}
            or not isinstance(page["deliveries"], list) or len(page["deliveries"]) > limit
            or not isinstance(page["next_cursor"], str) or not page["next_cursor"]
            or type(page["has_more"]) is not bool):
        raise ValueError(f"The service broke the contract with {place}.")
    for position, row in enumerate(page["deliveries"], 1):
        try:
            if (set(row) != set(FIELDS) or any(type(row[name]) is not kind for name, kind in FIELDS.items())
                    or not row["event_id"] or row["schema_version"] != SCHEMA_VERSION
                    or any(abs(value) >= 2**31 for value in row.values() if type(value) is int)
                    or not all(UTC_TIME.fullmatch(row[name]) for name in ("event_time", "ingested_at"))):
                raise ValueError
            for name in ("event_time", "ingested_at"):
                datetime.fromisoformat(row[name])  # Refuses a thirteenth month.
        except (ValueError, TypeError):
            raise ValueError(f"The service broke the contract with delivery {position} of {place}.") from None
    return page


def payload_digest(row):
    """Identify what a delivery says. A retry says the same but arrives later."""
    content = {name: value for name, value in row.items() if name != "ingested_at"}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def add_deliveries(db, load, deliveries):
    names = ("load", "position", *FIELDS, "payload_digest")
    db.executemany(f"INSERT INTO delivery ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})", [
        (load, position, *(row[name] for name in FIELDS), payload_digest(row))
        for position, row in enumerate(deliveries, 1)])


def merge(db, cursor, body, page, dedupe_key):
    """Keep the page as it came, then let increment.sql update the result. Return what changed."""
    load, = db.execute("SELECT coalesce(max(load), 0) + 1 FROM raw_page").fetchone()
    db.execute("INSERT INTO raw_page VALUES (?, ?, ?)", (load, cursor, body.decode("utf-8")))
    add_deliveries(db, load, page["deliveries"])
    changed = {"added": [], "withdrawn": []}
    for statement in INCREMENT:
        for kind, event_id in db.execute(statement, {"load": load, "dedupe_key": dedupe_key}).fetchall():
            changed[kind].append(event_id)
    return {"received": [row["event_id"] for row in page["deliveries"]], **changed}


def save(db, cursor, body, page, *, save_cursor, dedupe_key, report):
    """Save a page and the cursor behind it. The order decides what a crash between the two writes costs."""
    following = page["next_cursor"]
    if save_cursor == "after_data":
        with transaction(db):
            changed = merge(db, cursor, body, page, dedupe_key)
        report("saved", **changed)
        with transaction(db):
            move_cursor(db, following)
        report("saved", cursor=following)
    elif save_cursor == "with_data":
        with transaction(db):
            changed = merge(db, cursor, body, page, dedupe_key)
            move_cursor(db, following)
        report("saved", **changed, cursor=following)
    else:
        with transaction(db):
            move_cursor(db, following)
        report("saved", cursor=following)
        with transaction(db):
            changed = merge(db, cursor, body, page, dedupe_key)
        report("saved", **changed)


def sync(path, port, *, limit, save_cursor, dedupe_key, report, jitter):
    """Fetch and save pages until the service has no more. report(event, **facts) receives the worker's own log."""
    if save_cursor not in CURSOR_ORDERS or dedupe_key not in DEDUPE_KEYS:
        raise ValueError("Choose a listed save_cursor and dedupe_key.")
    with (contextlib.closing(connect(path)) as db,
          contextlib.closing(Client(port, limit, report, jitter)) as client):
        cursor = saved_cursor(db)
        report("start", cursor=cursor)
        visits = Counter([cursor])
        while True:
            body = client.fetch(cursor)
            page = check(body, cursor, limit)
            following = page["next_cursor"]
            news = bool(page["deliveries"]) or following != cursor
            if news:
                save(db, cursor, body, page, save_cursor=save_cursor, dedupe_key=dedupe_key, report=report)
            # An old page leads back to a known place, even if it claims to be the last one. Continue from there.
            known = following in visits
            if not page["has_more"] and not (known and news):
                break
            visits[following] += 1
            if visits[following] > MAX_VISITS:
                raise RuntimeError(f"The service keeps leading back to {following}.")
            cursor = following
        report("finish", cursor=following)
