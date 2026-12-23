"""Run the rewards service and its ingestion worker as separate processes, kill workers and start their successors.

Original synthetic data only. The service, the workers and the database share one container without a network. This
program supervises them. The feed comes from input/deliveries.jsonl, which the host adds to the project.
"""

import functools
import http.client
import itertools
import json
import multiprocessing
import os
import random
import shutil
import signal
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

import worker
from service import Faults, ManyFaults, Service
from workspace_io import parameters, read_rows, seed, write_rows

PROCESSES = multiprocessing.get_context("fork")  # A child continues with the open socket and the chosen crash.
MAX_WORKERS = 200
# The write that a crash between the two writes prevents.
SECOND_WRITE = {"after_data": "INSERT INTO saved_cursor", "with_data": "INSERT INTO saved_cursor",
                "before_data": "INSERT INTO raw_page"}


def title(statement):
    return " ".join(statement.split()[:3])


class Timeline:
    """Order the events of several processes, which append to the same file."""

    def __init__(self, path):
        self.path, self.began = path, time.monotonic()
        self.handle = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)

    def report(self, actor, event, **facts):
        entry = {"at_ms": round((time.monotonic() - self.began) * 1000), "actor": actor, "event": event, **facts}
        # Start on a new line, because a kill can cut the last line of another process in half.
        os.write(self.handle, b"\n" + json.dumps(entry).encode() + b"\n")

    def entries(self):
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.endswith("}")]


class Experiment:
    """One service, one database file and as many worker processes as it takes."""

    def __init__(self, feed, faults, *, retry_after=1, late=0, **options):
        self.folder = tempfile.TemporaryDirectory()
        self.path, self.options, self.workers = Path(self.folder.name, "awards.db"), options, 0
        self.timeline = Timeline(Path(self.folder.name, "timeline.jsonl"))
        self.report = functools.partial(self.timeline.report, "supervisor")
        self.report("ready", sqlite=sqlite3.sqlite_version)
        self.server = Service(feed, faults, functools.partial(self.timeline.report, "service"),
                              retry_after=retry_after, late=late)

    def __enter__(self):
        self.child = PROCESSES.Process(target=self.server.serve_forever, args=(0.1,))
        self.child.start()
        self.server.socket.close()  # Only the child listens.
        return self

    def __exit__(self, *_):
        self.child.kill()
        self.child.join()
        os.close(self.timeline.handle)
        self.folder.cleanup()

    def work(self, stop=lambda number, statement: False, lifetime=None):
        """Run one worker, and kill it before the statement that stop() picks or after its lifetime.

        Return its exit status: 0 at the end of the feed, 1 after an error and -9 after a kill.
        """
        self.workers += 1
        self.report("started", worker=self.workers)
        child = PROCESSES.Process(target=self._work, args=(stop,))
        child.start()
        child.join(lifetime)
        if child.is_alive():
            child.kill()
            child.join()
            self._settle()
        self.report("ended", worker=self.workers, status=child.exitcode)
        if child.exitcode:
            self.report("found", **self.look())
        return child.exitcode

    def finish(self, **options):
        """Run a worker that nobody kills. If the system does, for example for lack of memory, the run has failed."""
        if status := self.work(**options):
            answers = [entry["status"] for entry in self.timeline.entries() if entry["actor"] == "service"]
            failures = len(list(itertools.takewhile(lambda status: status != 200, reversed(answers))))
            raise RuntimeError(
                f"Worker {self.workers} ended with status {status} after {failures} failed answers in a row.")

    def _settle(self):
        """Wait until the service has logged its last answer to the dead worker. It serves one client at a time."""
        with closing(http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)) as connection:
            connection.request("GET", "/")
            connection.getresponse().read()

    def _work(self, stop):
        """Let SQLite announce each statement and commit, and Python's HTTP client each answer.

        The worker has no part in this.
        """
        connect, receive = sqlite3.connect, http.client.HTTPConnection.getresponse
        numbers, written = itertools.count(1), 0
        report = functools.partial(self.timeline.report, "database")

        def received(connection):
            response = receive(connection)
            self.timeline.report("client", "received", status=response.status,
                                 retry_after=response.headers["Retry-After"])
            return response

        def observed(*arguments, **settings):
            db = connect(*arguments, **settings)
            # With almost no memory, SQLite writes into its file before the commit. A kill can then leave half a change.
            db.execute("PRAGMA cache_size = 1")

            def announce(statement):
                nonlocal written
                if stop(next(numbers), statement):
                    report("next", statement=title(statement))
                    os.kill(os.getpid(), signal.SIGKILL)  # Nothing is flushed, closed or rolled back.
                if statement == "COMMIT" and db.total_changes > written:
                    report("commit", rows=db.total_changes - written)
                    written = db.total_changes

            db.set_trace_callback(announce)
            return db

        sqlite3.connect, http.client.HTTPConnection.getresponse = observed, received
        worker.sync(self.path, self.server.server_port, jitter=random.Random(f"{seed}-{self.workers}"),
                    report=functools.partial(self.timeline.report, "worker"), **self.options)

    def look(self):
        """Read what the database holds now. A copy keeps the repair after a crash for the next worker."""
        with tempfile.TemporaryDirectory(dir=self.folder.name) as folder:
            for file in self.path.parent.glob(self.path.name + "*"):  # including a journal
                shutil.copy(file, folder)
            copy = Path(folder, self.path.name)
            before = copy.read_bytes() if copy.exists() else b""
            with closing(sqlite3.connect(copy)) as db:
                def rows(query):
                    try:
                        return [list(row) for row in db.execute(query)]
                    except sqlite3.OperationalError:
                        return []  # The worker died before it had created the tables.

                return {"awards": rows("SELECT event_id, player, points FROM award ORDER BY event_id, award_key"),
                        "totals": rows("SELECT player, awards, points FROM player_total ORDER BY player"),
                        "conflicts": [name for name, in rows("SELECT event_id FROM conflict ORDER BY event_id")],
                        "cursor": "".join(cursor for cursor, in rows("SELECT cursor FROM saved_cursor")),
                        "pages": len(rows("SELECT load FROM raw_page")), "repaired": copy.read_bytes() != before}

    def dataset(self, name):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(worker.DATASETS[name])]


def story(run, crash):
    """One sync whose worker may die on the last page, its successor, and the next scheduled sync."""
    if crash:
        second, end = SECOND_WRITE[run.options["save_cursor"]], f"after-{run.server.published}"
        status = run.work(lambda number, statement: statement.startswith(second) and end in statement)
        if status != -signal.SIGKILL:
            raise RuntimeError(f"Worker 1 ended with status {status}. It never ran a statement that starts with "
                               f"{second!r} and holds {end!r}.")
    run.finish()
    run.finish()


def storm(run, crash):
    """Start worker after worker until one reaches the end. Some give up, and a crash kills each at a random moment."""
    chance = random.Random(seed)
    for number in range(1, MAX_WORKERS + 1):
        # Each worker may live a little longer than the one before it.
        if run.work(lifetime=chance.uniform(0, 0.006 * number) if crash else None) == 0:
            return
    raise RuntimeError(f"{MAX_WORKERS} workers did not reach the end of the feed.")


def calm_statements(start):
    """List every SQL statement of a worker that nobody kills."""
    with start() as run:
        run.finish(stop=lambda number, statement: run.timeline.report("database", "ran", statement=title(statement)))
        return [entry["statement"] for entry in run.timeline.entries() if entry["event"] == "ran"]


def crash_map(start, count):
    """Kill a worker before its first statement, another one before its second, and so on. A successor then finishes."""
    for number in range(1, count + 1):
        with start() as run:
            if run.work(lambda now, statement: now == number) != -signal.SIGKILL:
                raise RuntimeError(f"No worker died before statement {number}.")
            run.finish()
            yield {"number": number, "end": run.look(), "timeline": run.timeline.entries(),
                   **{name: run.dataset(name) for name in worker.DATASETS}}


def main():
    mode, faults = parameters["mode"], [parameters[name] for name in ("rate_limit", "repeated_page", "outage")]

    def start():
        return Experiment(
            read_rows("input/deliveries.jsonl"), ManyFaults() if mode == "storm" else Faults(*faults),
            limit=parameters["page_size"], save_cursor=parameters["save_cursor"], dedupe_key=parameters["dedupe_key"],
            retry_after=parameters["retry_after"], late=parameters["late_deliveries"])

    if mode == "crash_map":
        statements = calm_statements(start)
        write_rows("statements/part-00000.jsonl", ({"statement": statement} for statement in statements))
        write_rows("crash_map/part-00000.jsonl", crash_map(start, len(statements)))
        return
    play = {"story": story, "storm": storm}[mode]
    with start() as run:
        play(run, parameters["crash"])
        write_rows("timeline/part-00000.jsonl", run.timeline.entries())
        for name in worker.DATASETS:
            write_rows(f"{name}/part-00000.jsonl", run.dataset(name))


if __name__ == "__main__":
    main()
