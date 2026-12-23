"""Check the ingestion worker on its own: HTTP answers, the page contract, its way through the feed, and its SQL."""

import contextlib
import itertools
import json
import random
import shutil
import socket
import sqlite3
import tempfile
import threading
import unittest
import urllib.parse
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch

from ingestion.project import worker
from ingestion.project.service import Faults, Service
from ingestion.reconcile import RESULT, refresh, replay, result_digest
from tests.ingestion_support import FEED, answer, page, serving

DESIGN = {"limit": 2, "save_cursor": "after_data", "dedupe_key": "event_id"}


class WorkerCase(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()), "awards.db")
        self.log = []
        self.sleep = self.enterContext(patch.object(worker.time, "sleep"))

    def report(self, event, **facts):
        self.log.append((event, facts))

    def sync(self, port, **changes):
        worker.sync(self.path, port, report=self.report, jitter=random.Random(1), **{**DESIGN, **changes})

    def published(self):
        with contextlib.closing(worker.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return {name: [dict(row) for row in db.execute(query)] for name, query in worker.DATASETS.items()}

    def cursor(self):
        return "".join(row["cursor"] for row in self.published()["saved_cursor"])

    def assert_complete(self, feed=FEED):
        self.assertEqual(result_digest(self.published()), result_digest(refresh(feed)))
        self.assertEqual(self.cursor(), f"after-{len(feed)}")


class ClientTest(WorkerCase):
    def fetch(self, *answers):
        with serving(answers) as (port, asked):
            with contextlib.closing(worker.Client(port, 2, self.report, random.Random(1))) as client:
                try:
                    return client.fetch("after-2"), asked
                except RuntimeError as error:
                    return error, asked

    def test_every_incomplete_answer_is_asked_for_again(self):
        good = page(FEED[2:], "after-4", False)
        failures = {"503": answer(503), "408": answer(408), "425": answer(425), "a huge error page": b"HTTP/1.1 503 Busy\r\nContent-Length: 5000000000\r\n\r\n",
                    "a body that ends early": good[:-10], "headers that end early": good[:40],
                    "a status line that ends early": good[:5], "a connection without an answer": b""}
        for name, failure in failures.items():
            with self.subTest(name=name):
                body, asked = self.fetch(failure, good)
                self.assertEqual(json.loads(body)["next_cursor"], "after-4")
                self.assertEqual(asked, ["/v1/deliveries?limit=2&cursor=after-2"] * 2)

    def test_answers_that_cannot_improve_stop_at_once(self):
        for name, first in {"404": answer(404), "301": answer(301), "too long to wait": answer(429, Retry_After=31),
                            "no end in sight": answer(503, Retry_After="9" * 400),
                            "too large": b"HTTP/1.1 200 OK\r\nContent-Length: 5000000000\r\n\r\n"}.items():
            with self.subTest(name=name):
                error, asked = self.fetch(first)
                self.assertIsInstance(error, RuntimeError)
                self.assertEqual(len(asked), 1)

    def test_gives_up_without_waiting_once_more(self):
        error, asked = self.fetch(*[answer(503)] * worker.MAX_TRIES)
        self.assertIn("No complete answer after 6 tries. The last one: 503.", str(error))
        self.assertEqual((len(asked), self.sleep.call_count), (worker.MAX_TRIES, worker.MAX_TRIES - 1))

    def test_a_service_that_nobody_reaches_is_asked_again(self):
        with contextlib.closing(socket.create_server(("127.0.0.1", 0))) as taken:
            port = taken.getsockname()[1]  # Nobody listens here any more.
        with contextlib.closing(worker.Client(port, 2, self.report, random.Random(1))) as client:
            with self.assertRaisesRegex(RuntimeError, "after 6 tries. The last one: ConnectionRefusedError."):
                client.fetch("")
        self.assertEqual(len(self.log), worker.MAX_TRIES - 1)

    def test_waits_at_least_as_long_as_asked(self):
        soon = datetime.now(UTC) + timedelta(seconds=20)
        headers = {"7": 7, "0": 0, format_datetime(soon, usegmt=True): 18, soon.strftime("%A, %d-%b-%y %H:%M:%S GMT"): 18,
                   soon.strftime("%a %b %d %H:%M:%S %Y"): 18, "Mon, 05 Jan 2026 10:00:00 GMT": 0, "soon": 0,
                   "Mon, 05 Jan 2026 10:00:00 +99999999999999999999": 0}
        for header, least in headers.items():
            with self.subTest(header=header):
                self.fetch(answer(429, Retry_After=header), page([], "after-2", False))
                waited = self.sleep.call_args.args[0]
                self.assertGreater(waited, least)
                self.assertLess(waited, least + 2.5)


    def test_a_refusal_counts_on_every_try(self):
        self.fetch(answer(503), answer(429, Retry_After=7), answer(503, Retry_After=3), page([], "after-2", False))
        waited = [call.args[0] for call in self.sleep.call_args_list]
        self.assertEqual([int(seconds) for seconds in waited], [0, 7, 3])

    def test_a_refusal_counts_even_if_the_rest_of_it_is_missing(self):
        refusal = answer(429, b'{"error":"Too many requests."}', Retry_After=7)
        start = refusal.index(b"\r\n\r\n") + 4
        for name, first in {"no body": refusal[:start], "half a body": refusal[:-15],
                            "no length": b"HTTP/1.1 429 Slow Down\r\nRetry-After: 7\r\n\r\n"}.items():
            with self.subTest(name=name):
                self.log.clear()
                self.fetch(first, page([], "after-2", False))
                self.assertGreater(self.sleep.call_args.args[0], 7)
                self.assertEqual([(facts["reason"], facts["retry_after"]) for _, facts in self.log], [(429, 7)])


class ContractTest(WorkerCase):
    def test_a_page_that_breaks_the_contract_saves_nothing(self):
        row = FEED[2]
        broken = {
            "another schema version": {**row, "schema_version": 2}, "text as points": {**row, "points": "8"},
            "a boolean as player": {**row, "player": True}, "a number that no column holds": {**row, "points": 2**31},
            "an empty ID": {**row, "event_id": ""}, "local time": {**row, "event_time": "2026-01-05T10:00:00+01:00"},
            "a thirteenth month": {**row, "event_time": "2026-13-05T10:00:00Z"}, "an unknown field": {**row, "team": 1},
            "a missing field": {name: row[name] for name in list(row)[1:]}, "no object": ["A"],
        }
        for name, delivery in broken.items():
            with self.subTest(name=name), serving([page([FEED[0], delivery], "after-2", True)]) as (port, _):
                with self.assertRaisesRegex(ValueError, "broke the contract with delivery 2 of the page at the start"):
                    self.sync(port)
        good = page(FEED[:2], "after-2", True).partition(b"\r\n\r\n")[2]
        for name, content in {"too many rows": page(FEED, "after-4", False), "no cursor": page(FEED[:2], "", True),
                              "a word instead of a flag": page(FEED[:2], "after-2", "yes"), "a list": answer(body=b"[]"),
                              "no JSON": answer(body=b"<html>"), "a byte order mark": answer(body=b"\xef\xbb\xbf" + good),
                              "another encoding": answer(body=good.decode().encode("utf-16")),
                              "lists in lists": answer(body=b"[" * 200_000)}.items():
            with self.subTest(name=name), serving([content]) as (port, _):
                with self.assertRaisesRegex(ValueError, "broke the contract with the page at the start"):
                    self.sync(port)
        self.assertEqual({name: rows for name, rows in self.published().items() if rows}, {})

    def test_an_unknown_design_never_starts(self):
        for change in ({"save_cursor": "with-data"}, {"dedupe_key": "event-id"}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "listed"):
                self.sync(0, **change)


class WayThroughTheFeedTest(WorkerCase):
    """Script what the project's own service cannot send."""

    first, second = page(FEED[:2], "after-2", True), page(FEED[2:], "after-4", False)

    def start_at(self, *answers, cursor):
        """Continue in a database whose cursor is already behind some pages."""
        with contextlib.suppress(RuntimeError), serving([*answers, *[answer(404)]]) as (port, _):
            self.sync(port)
        self.assertEqual(self.cursor(), cursor)

    def test_an_old_page_after_a_restart_is_no_dead_end(self):
        feed = [{**row, "event_id": f"E{number}"} for number, row in enumerate(FEED + FEED)]
        pages = [page(feed[at:at + 2], f"after-{at + 2}", at < 6) for at in range(0, 8, 2)]
        for save_cursor in ("after_data", "with_data"):
            with self.subTest(save_cursor=save_cursor):
                self.path.unlink(missing_ok=True)
                self.start_at(*pages[:2], cursor="after-4")
                with serving([pages[0], *pages[1:]]) as (port, asked):
                    self.sync(port, save_cursor=save_cursor)
                self.assertEqual([path.rpartition("=")[2] for path in asked], ["after-4", "after-2", "after-4", "after-6"])
                self.assert_complete(feed)

    def test_an_old_last_page_does_not_end_the_sync(self):
        grown = [*FEED, {**FEED[3], "event_id": "D"}]
        with serving([self.first, self.second]) as (port, _):
            self.sync(port)
        with serving([self.second, page(grown[4:], "after-5", False)]) as (port, asked):
            self.sync(port)
        self.assertEqual(len(asked), 2)
        self.assert_complete(grown)

    def test_a_service_that_always_leads_back_ends_the_sync(self):
        with serving(itertools.repeat(self.first)) as (port, asked), self.assertRaisesRegex(RuntimeError, "after-2"):
            self.sync(port)
        self.assertEqual(len(asked), worker.MAX_VISITS + 1)
        self.assertEqual(self.cursor(), "after-2")

    def test_a_cursor_is_sent_back_as_it_came(self):
        pages = [page(FEED[:2], "x/9 ü?&", True), page(FEED[2:], "0", False)]
        with serving(pages) as (port, asked):
            self.sync(port)
        self.assertEqual([urllib.parse.parse_qs(path.partition("?")[2]).get("cursor") for path in asked], [None, ["x/9 ü?&"]])
        self.assertEqual(self.cursor(), "0")

    def test_a_sync_that_gives_up_leaves_the_cursor_where_it_was(self):
        self.start_at(self.first, *[answer(503)] * worker.MAX_TRIES, cursor="after-2")
        self.assertEqual([row["event_id"] for row in self.published()["awards"]], ["A", "B"])
        with serving([self.second]) as (port, _):
            self.sync(port)
        self.assert_complete()

    def test_empty_feeds_and_empty_pages(self):
        with serving([page([], "after-0", False)]) as (port, _):
            self.sync(port)
        with serving([page([], "after-2", True), self.second]) as (port, asked):
            self.sync(port)
        self.assertEqual(len(asked), 2)
        self.assertEqual([row["event_id"] for row in self.published()["awards"]], ["A", "C"])
        self.assertEqual(result_digest(replay(self.published()["raw_pages"])), result_digest(self.published()))

    def test_a_half_written_file_is_repaired_by_the_next_worker(self):
        """Stop inside a transaction whose changes already reached the file, as a kill during a commit would."""
        with serving([self.first, answer(404)]) as (port, _), self.assertRaises(RuntimeError):
            self.sync(port)
        half = self.path.with_name("half.db")
        with contextlib.closing(worker.connect(self.path)) as db:
            before = self.path.read_bytes()
            db.execute("PRAGMA cache_size = 1")  # Write to the file as soon as the smallest cache is full.
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM award")
            db.executemany("INSERT INTO raw_page VALUES (?, '', ?)", [(load, "x" * 4000) for load in range(10, 60)])
            for suffix in ("", "-journal"):
                shutil.copy(f"{self.path}{suffix}", f"{half}{suffix}")
            db.execute("ROLLBACK")
        self.assertNotEqual(half.read_bytes()[:len(before)], before)
        self.path = half
        with serving([self.second]) as (port, asked):
            self.sync(port)
        self.assertEqual(asked, ["/v1/deliveries?limit=2&cursor=after-2"])
        self.assert_complete()

    def test_two_workers_at_the_same_time(self):
        self.sleep.side_effect = None
        for save_cursor in ("after_data", "with_data"):
            with self.subTest(save_cursor=save_cursor):
                self.path.unlink(missing_ok=True)
                worker.connect(self.path).close()
                servers = [Service(FEED, Faults(repeated_page=True), lambda *_, **__: None) for _ in range(2)]
                threads = [threading.Thread(target=server.serve_forever, args=(0.01,)) for server in servers]
                syncs = [threading.Thread(target=self.sync, args=(server.server_port,), kwargs={"save_cursor": save_cursor})
                         for server in servers]
                for thread in [*threads, *syncs]:
                    thread.start()
                for thread in syncs:
                    thread.join()
                for server, thread in zip(servers, threads):
                    server.shutdown()
                    thread.join()
                    server.server_close()
                self.assert_complete()


class IncrementTest(unittest.TestCase):
    """Compare increment.sql in both engines with a full pass over random feeds."""

    def feed(self, seed):
        chance, rows = random.Random(seed), []
        for number in range(chance.randint(1, 24)):
            fresh = {**FEED[0], "event_id": f"E{chance.randint(0, 9)}", "player": chance.randint(1, 3),
                     "points": chance.randint(1, 3), "source_partition": chance.randint(0, 1)}
            rows.append(fresh if not rows or chance.random() < 0.4 else {**chance.choice(rows), "ingested_at": f"later {number}"})
        size = chance.randint(1, 5)
        pages = [rows[start:start + size] for start in range(0, len(rows), size)]
        return rows, [entry for entry in pages for _ in range(chance.choice((1, 1, 2)))]

    def in_sqlite(self, pages):
        with contextlib.closing(worker.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            for number, rows in enumerate(pages, 1):
                page = {"deliveries": rows}
                worker.merge(db, "", json.dumps(page).encode(), page, "event_id")
            return {name: [dict(row) for row in db.execute(worker.DATASETS[name])] for name in (*RESULT, "raw_pages")}

    def test_both_engines_match_a_full_pass(self):
        withdrawn = 0
        for seed in range(120):
            rows, pages = self.feed(seed)
            published, expected = self.in_sqlite(pages), result_digest(refresh(rows))
            self.assertEqual(result_digest(published), expected, seed)
            withdrawn += bool(published["quarantine"])
            if seed < 40:
                self.assertEqual(result_digest(replay(published["raw_pages"])), expected, seed)
        self.assertGreater(withdrawn, 20)

    def test_a_total_may_need_more_than_32_bits(self):
        rows = [{**FEED[0], "event_id": name, "points": 2**31 - 1} for name in "AB"]
        published = self.in_sqlite([rows])
        self.assertEqual(published["player_totals"], [{"player": 7, "awards": 2, "points": 2**32 - 2}])
        self.assertEqual(result_digest(published), result_digest(refresh(rows)))
        self.assertEqual(result_digest(published), result_digest(replay(published["raw_pages"])))

    def test_sql_files_are_split_where_a_statement_ends(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(worker, "__file__", f"{folder}/worker.py"):
            Path(folder, "some.sql").write_text(
                "-- first; line\nSELECT ';' ; SELECT 2; -- keep; this\nSELECT 3 -- and; this\n  AS \"a;b\";\n\nSELECT 4\n")
            found = worker.statements("some.sql")
            Path(folder, "other.sql").write_text("SELECT 1; -- the end; really\n/* nor\nthis; */ -- or this")
            self.assertEqual(worker.statements("other.sql"), ["SELECT 1;"])
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            self.assertEqual([db.execute(statement).fetchone()[0] for statement in found], [";", 2, 3, 4])

    def test_no_statement_reads_a_whole_table(self):
        page, ran = {"deliveries": FEED[:2]}, []
        with contextlib.closing(worker.connect(":memory:")) as db:
            db.set_trace_callback(ran.append)
            worker.merge(db, "", json.dumps(page).encode(), page, "none")
            worker.move_cursor(db, "after-2")
            db.set_trace_callback(None)
            self.assertGreater(len(ran), len(worker.INCREMENT))
            for statement in ran:
                steps = [row[3] for row in db.execute(f"EXPLAIN QUERY PLAN {statement}")]
                self.assertEqual([step for step in steps if step.startswith("SCAN")], [], statement)


if __name__ == "__main__":
    unittest.main()
