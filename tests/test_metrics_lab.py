"""Check the metrics exercise behind the page, its loopback API and the recorded evidence."""

import contextlib
import functools
import io
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import duckdb

from lakehouse.runner.server import LABS, NotebookHandler, open_lab
from metrics import acceptance
from metrics.lab import CHOICES, OWN, REFUNDS, SUPERVISOR, SURPRISES, MetricsLab, project_files, read_lines
from metrics.reconcile import failing_tests
from tests.metrics_builds import render
from tests.metrics_support import LocalCase, local, recorded, story_of
from tests.warehouse_support import file_of
from tests.workspace_support import ROOT, FakeDocker, complete, guest
from warehouse.lab import PAGES
from warehouse.lab import project_files as warehouse_files
from workspace_runner import container, runs

SAFE = {name: acceptance.SETTINGS[name] for name in CHOICES}
REQUEST = {"project": "rewards-metrics", "cancel_after_rows": 0, **SAFE}


def load_evidence():
    return json.loads((ROOT / "docs/evidence/metrics.json").read_text())


class ProjectTest(unittest.TestCase):
    def test_the_dbt_project_of_the_warehouse_stage_is_there_unchanged(self):
        files, older = project_files(), warehouse_files()
        self.assertEqual(files[SUPERVISOR], older["main.py"])
        for name, body in older.items():
            if name.startswith(("models/", "macros/", "tests/")) or name in ("dbt_project.yml", "profiles.yml", "input/moves.jsonl"):
                self.assertEqual(files[name], body, name)
        self.assertTrue(files[PAGES].startswith(older[PAGES]))
        self.assertEqual([page["load"] for page in read_lines(files[PAGES])], list(range(1, 12)))
        # Whatever this stage adds has a name of its own. Only these files take the place of others.
        own = {path.relative_to(OWN).as_posix() for path in OWN.rglob("*") if path.is_file()}
        self.assertEqual(own & older.keys(), {"main.py", "choices.json", "parameters.json", PAGES, "input/builds.jsonl"})

    def test_the_defaults_of_the_project_are_the_safe_ones(self):
        self.assertEqual(json.loads(project_files()["parameters.json"]), acceptance.SETTINGS)


# Small tables that fit each other. Player 1 starts on 4 January, players 2 and 3 a day later. Three of the refunds count.
SMALL = {
    "fct_award": [("A", 1, 10, "2026-01-04"), ("B", 1, 5, "2026-01-05"), ("C", 2, 7, "2026-01-05"), ("D", 2, 3, "2026-01-06"),
                  ("E", 3, 4, "2026-01-05")],
    "refund": [("R1", "A", 1, "counts"), ("R2", "B", 5, "counts"), ("R3", "E", 2, "counts"), ("R4", "C", 99, "contradiction"),
               ("R5", "Z", 0, "no award")],
    "cohort_day": [("2026-01-04", 0, 1, 1, 10, 1, 9), ("2026-01-04", 1, 1, 1, 5, 5, 0),
                   ("2026-01-05", 0, 2, 2, 11, 2, 9), ("2026-01-05", 1, 1, 1, 3, 0, 3)],
    "cohort_total": [("2026-01-04", 1, 2, 15, 6, 9, 9.0), ("2026-01-05", 2, 3, 14, 2, 12, 6.0)],
}
COLUMNS = {"fct_award": "event_id VARCHAR, player INTEGER, points BIGINT, date_key DATE",
           "refund": "refund_id VARCHAR, event_id VARCHAR, points BIGINT, state VARCHAR",
           "cohort_day": "cohort_day DATE, day_number INTEGER, players BIGINT, awards BIGINT, gross_points BIGINT, "
                         "refunded_points BIGINT, net_points BIGINT",
           "cohort_total": "cohort_day DATE, players BIGINT, awards BIGINT, gross_points BIGINT, refunded_points BIGINT, "
                           "net_points BIGINT, net_points_per_player DOUBLE"}
ADD_UP, STARTED, ONCE, SHOWS, RATIO, FIT, STAY = OWN_TESTS = (
    "cohorts_add_up", "cohorts_start_with_the_first_award", "each_day_has_one_row", "each_day_shows_its_awards",
    "ratios_come_from_the_totals", "refunds_fit_their_awards", "refunds_stay_on_the_day_of_their_award")


def small(**changes):
    """Replace, add or remove rows: a number names the row, None removes it, and "more" holds the new ones."""
    tables = {}
    for name, rows in SMALL.items():
        change = changes.get(name, {})
        tables[name] = [row for number, row in enumerate(rows) if number not in change]
        tables[name] += [row for number, row in change.items() if number != "more" and row] + change.get("more", [])
    return tables


# What is wrong, the tables, and the tests of the project that must find it. No other one may complain.
MISTAKES = {
    "nothing": (small(), []),
    "an empty warehouse": (dict.fromkeys(SMALL, []), []),
    "nothing, although one player has two awards on a day": (small(
        fct_award={"more": [("G", 1, 2, "2026-01-05")]}, cohort_day={1: ("2026-01-04", 1, 1, 2, 7, 5, 2)},
        cohort_total={0: ("2026-01-04", 1, 3, 17, 6, 11, 11.0)}), []),
    "a day without its points left": (small(cohort_day={3: ("2026-01-05", 1, 1, 1, 3, 0, None)}), [ADD_UP, STAY]),
    "an award too many": (small(cohort_day={2: ("2026-01-05", 0, 2, 3, 11, 2, 9)}), [ADD_UP, SHOWS]),
    "a point too many": (small(cohort_day={2: ("2026-01-05", 0, 2, 2, 12, 2, 9)}), [ADD_UP, SHOWS, STAY]),
    "a point too few that is left": (small(cohort_day={2: ("2026-01-05", 0, 2, 2, 11, 2, 8)}), [ADD_UP, STAY]),
    "a refund that only the points left show on another day": (
        small(cohort_day={0: ("2026-01-04", 0, 1, 1, 10, 1, 10), 1: ("2026-01-04", 1, 1, 1, 5, 5, -1)}), [STAY]),
    "refunded points in another cohort of the same day": (
        small(cohort_day={1: ("2026-01-04", 1, 1, 1, 5, 3, 2), 2: ("2026-01-05", 0, 2, 2, 11, 4, 7)}), [STAY]),
    "no cohorts at all": (small(cohort_day=dict.fromkeys(range(4))), [ADD_UP, STARTED, SHOWS, STAY]),
    "refunded points although no refund counts": (small(refund=dict.fromkeys(range(3))), [ADD_UP, STAY]),
    "a refunded point on a day without refunds": (small(cohort_day={3: ("2026-01-05", 1, 1, 1, 3, 1, 3)}), [ADD_UP, STAY]),
    "a day that lost its row, and one refunded point with it": (small(cohort_day={0: None}), [ADD_UP, STARTED, SHOWS, STAY]),
    "a refunded point on the next day": (
        small(cohort_day={0: ("2026-01-04", 0, 1, 1, 10, 0, 10), 1: ("2026-01-04", 1, 1, 1, 5, 6, -1)}), [STAY]),
    "a cohort with too many players": (small(cohort_day={2: ("2026-01-05", 0, 3, 2, 11, 2, 9)}), [STARTED, SHOWS]),
    "a player too many on a later day": (small(cohort_day={3: ("2026-01-05", 1, 2, 1, 3, 0, 3)}), [SHOWS]),
    "an award of midnight on the day before": (small(cohort_day={2: ("2026-01-05", 0, 2, 3, 14, 2, 12), 3: None}), [SHOWS]),
    "a point that moved to the next day": (
        small(cohort_day={2: ("2026-01-05", 0, 2, 2, 10, 2, 8), 3: ("2026-01-05", 1, 1, 1, 4, 0, 4)}), [SHOWS]),
    "a row for a day without awards": (small(cohort_day={"more": [("2026-01-04", 2, 0, 0, 0, 0, 0)]}), [SHOWS]),
    "a row without numbers for a day without awards": (small(cohort_day={"more": [("2026-01-04", 2, *[None] * 5)]}), [SHOWS]),
    "a first day without numbers for a cohort that nobody has started": (small(cohort_day={"more": [("2026-01-06", 0, *[None] * 5)]}), [SHOWS]),
    "a day without its players": (small(cohort_day={2: ("2026-01-05", 0, None, 2, 11, 2, 9)}), [STARTED, SHOWS]),
    "a day without its refunded points": (small(cohort_day={3: ("2026-01-05", 1, 1, 1, 3, None, 3)}), [STAY]),
    "a cohort that nobody has started": (small(cohort_day={"more": [("2026-01-06", 0, 1, 0, 0, 0, 0)]}), [STARTED, SHOWS]),
    "two players in the cohort of the day before": (
        small(cohort_day={1: ("2026-01-04", 1, 3, 3, 16, 7, 9), 2: None, 3: ("2026-01-04", 2, 1, 1, 3, 0, 3)}), [STARTED, SHOWS, STAY]),
    "a day in two rows that add up to it": (
        small(cohort_day={1: ("2026-01-04", 1, 1, 1, 5, 0, 5), "more": [("2026-01-04", 1, 0, 0, 0, 5, -5)]}), [ONCE, SHOWS, STAY]),
    "a day in two equal rows": (small(cohort_day={"more": [("2026-01-05", 1, 1, 1, 3, 0, 3)]}), [ADD_UP, ONCE]),
    "an average of ratios": (small(cohort_total={1: ("2026-01-05", 2, 3, 14, 2, 12, 3.75)}), [RATIO]),
    "a total without its ratio": (small(cohort_total={1: ("2026-01-05", 2, 3, 14, 2, 12, None)}), [RATIO]),
    "a total without any number for a cohort that does not exist": (small(cohort_total={"more": [("2026-01-06", *[None] * 6)]}), [RATIO]),
    "a cohort without its size": (small(cohort_total={1: ("2026-01-05", None, 3, 14, 2, 12, None)}), [RATIO]),
    "a ratio for a cohort without its size": (small(cohort_total={1: ("2026-01-05", None, 3, 14, 2, 12, 6.0)}), [RATIO]),
    "a ratio for a cohort without players": (small(cohort_total={1: ("2026-01-05", 0, 3, 14, 2, 12, 6.0)}), [RATIO]),
    "a ratio without points": (small(cohort_total={1: ("2026-01-05", 2, 3, 14, 2, None, 6.0)}), [RATIO]),
    "a refund that is larger than its award": (
        small(refund={0: ("R1", "A", 11, "counts")}, cohort_day={0: ("2026-01-04", 0, 1, 1, 10, 11, -1)}), [FIT]),
    "two refunds that are together larger than their award": (
        small(refund={"more": [("R6", "A", 10, "counts")]}, cohort_day={0: ("2026-01-04", 0, 1, 1, 10, 11, -1)}), [FIT]),
    "a refund of nothing beside another one": (small(refund={"more": [("R6", "A", 0, "counts")]}), [FIT]),
    "a refund that gives points": (
        small(refund={"more": [("R6", "A", -2, "counts"), ("R7", "A", 2, "counts")]}), [FIT]),
}


def complaints(tables, tests):
    """Return the names of the tests that find a row."""
    with duckdb.connect() as db:
        db.execute("CREATE SCHEMA rewards")
        for name, rows in tables.items():
            db.execute(f"CREATE TABLE rewards.{name} ({COLUMNS[name]})")
            if rows:
                db.executemany(f"INSERT INTO rewards.{name} VALUES ({', '.join('?' * len(rows[0]))})", rows)
        return [name for name, text in tests.items()
                if db.execute(render(text, {"ref": lambda name: f"rewards.{name}"})).fetchall()]


def rows_of(name, tables):
    columns = [column.split()[0] for column in COLUMNS[name].split(", ")]
    return [dict(zip(columns, row, strict=True)) for row in tables[name]]


def worked_out(tables):
    """The cohorts of small tables, from their awards and refunds."""
    awards, first, days = rows_of("fct_award", tables), {}, {}
    for award in awards:
        first[award["player"]] = min(award["date_key"], first.get(award["player"], award["date_key"]))
    for award in awards:
        cohort = first[award["player"]]
        row = days.setdefault((cohort, award["date_key"]), {
            "cohort_day": cohort, "day_number": (date.fromisoformat(award["date_key"]) - date.fromisoformat(cohort)).days,
            "players": set(), "awards": 0, "gross_points": 0, "refunded_points": 0})
        row["players"].add(award["player"])
        row["awards"] += 1
        row["gross_points"] += award["points"]
        row["refunded_points"] += sum(refund["points"] for refund in rows_of("refund", tables)
                                      if refund["event_id"] == award["event_id"] and refund["state"] == "counts")
    return [{**row, "players": len(row["players"]), "net_points": row["gross_points"] - row["refunded_points"]} for row in days.values()]


class DbtTestsTest(unittest.TestCase):
    def test_each_test_of_the_project_finds_its_own_mistakes_and_no_others(self):
        tests = {name: project_files()[f"tests/{name}.sql"].decode() for name in OWN_TESTS}
        self.assertEqual({path.stem for path in (OWN / "tests").iterdir()}, set(tests))
        # With a severity of its own, a test could fail without closing the gate.
        for name in (*(f"tests/{test}.sql" for test in tests), "models/metrics/metrics.yml"):
            self.assertNotRegex(project_files()[name].decode(), "config|severity", name)
        for name, (tables, wanted) in MISTAKES.items():
            with self.subTest(mistake=name):
                self.assertEqual(complaints(tables, tests), wanted)
                # The acceptance check asks the same questions in Python. It sees no refunds, so it cannot ask whether they fit.
                report = {table: rows_of(table, tables) for table in ("cohort_day", "cohort_total")}
                self.assertEqual(failing_tests(report, {"cohort_day": worked_out(tables)}), [test for test in wanted if test != FIT])


class LabCase(LocalCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.lab = MetricsLab(self.root)
        self.project = self.lab.workspace.project("rewards-metrics")

    @contextlib.contextmanager
    def running(self, runner=recorded):
        real = runs.execute
        with patch("workspace_runner.runs.execute", lambda project, **options: real(project, runner=runner, **options)):
            yield


class LabTest(LabCase):
    def test_a_choice_runs_and_gets_the_right_numbers_beside_it(self):
        with self.running():
            view = self.lab.run({**REQUEST, "refunds": "join_first", "late_refund": False})["project"]
        found, current = view["current"]["summary"], view["current"]["datasets"]
        self.assertEqual(view["errors"], {})
        self.assertEqual(set(found["files"]), set(project_files()))
        self.assertEqual([build["cohort_total"][0]["net_points"] for build in found["builds"]], [4, 10, 10, 12])
        self.assertEqual([row["net_points"] for row in current["cohort_total"]], [12, 40, 7])  # Award H counts twice.
        self.assertEqual([row["net_points"] for row in found["builds"][-1]["cohort_total"]], [12, 30, 7])
        self.assertEqual({award["event_id"]: award["load"] for award in found["fct_award"]},
                         {"A": 1, "B": 2, "D": 5, "E": 8, "F": 9, "G": 9, "H": 10, "J": 10, "I": 11})
        self.assertEqual([(refund["refund_id"], refund["load"], refund["state"]) for refund in found["refund"]],
                         [("R1", 9, "counts"), ("R2", 10, "counts"), ("R3", 10, "counts")])

    def test_a_single_story_says_the_same_as_the_recorded_run_with_all_of_them(self):
        """The public page takes its stories out of the recorded runs. The local page starts a run for each story."""
        for choice in ({"clock": "utc", "export": "append"}, {"day": "session", "refunds": "drop_award", "split_refund": False}):
            with self.subTest(choice=choice), self.running(local):
                self.lab.run({**REQUEST, **choice})
                found, wanted = self.project.snapshot()[2], story_of({**acceptance.SETTINGS, **choice})
                for build in [*found["builds"], *wanted["builds"]]:
                    del build["refunds"]  # The stories share two builds, and there the raw table still holds the refunds of all.
                self.assertEqual(found, wanted)

    def test_edited_raw_rows_change_what_is_expected(self):
        refunds = read_lines(self.project.read(REFUNDS))
        self.project.write(REFUNDS, file_of([*refunds, {**refunds[-1], "refund_id": "R9", "event_id": "X"},
                                             {**refunds[0], "points": 2}]))
        with self.running():  # The rows are those of the original project, so they are wrong now.
            found = self.lab.run(REQUEST)["project"]["current"]["summary"]
        self.assertEqual(found["builds"][-1]["cohort_total"][0]["net_points"], 9)  # R1 contradicts itself.
        self.assertEqual({refund["refund_id"]: refund["state"] for refund in found["refund"]},
                         {"R1": "contradiction", "R2": "counts", "R3": "counts", "R5": "counts", "R9": "no award"})

    def test_a_file_that_is_no_table_has_a_problem_and_no_rows(self):
        from tests import metrics_support

        def broken(settings, real=metrics_support.story_of):
            datasets = real(settings)
            return {**datasets, "exports": [{**file, "text": "cohort_day;points\n"} for file in datasets["exports"]]}

        with self.running(), patch.object(metrics_support, "story_of", broken):
            found = self.lab.run(REQUEST)["project"]["current"]["summary"]
        self.assertEqual([(build["files"][0]["rows"], build["files"][0]["problem"]) for build in found["builds"]],
                         [(None, "Its columns are cohort_day;points.")] * 4)

    def test_projects_get_the_limits_and_the_image_that_dbt_needs(self):
        self.assertEqual(self.project.limits, {"memory_mb": 512, "cpu_percent": 100, "pids": 64, "timeout_seconds": 120})
        self.assertIs(container.choose_runtime(self.project.files()), container.RUNTIMES["dbt"])

    def test_a_learner_can_add_models_and_tests(self):
        for number in range(6):
            self.project.write(f"models/own_{number}.sql", b"select 1 as one\n")
            self.project.write(f"tests/own_{number}.sql", b"select 1 where false\n")
        with self.running():
            self.assertEqual(self.lab.run(REQUEST)["project"]["errors"], {})

    def test_only_listed_choices_are_accepted(self):
        for change in ({"refunds": "never"}, {"day": None}, {"clock": "Europe/Berlin"}, {"late_refund": 1}, {"project": "rewards-a"}, {"mode": "story"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.lab.run({**REQUEST, **change})

    def test_output_of_another_program_has_no_verdict(self):
        with self.running(guest(complete(rows=[{"team": 1, "total": 2}]))):
            result = self.lab.run(REQUEST)["project"]
        self.assertIsNone(result["current"]["summary"])
        self.assertEqual(result["errors"], {})


class ApiTest(LabCase):
    def setUp(self):
        super().setUp()

        class Quiet(NotebookHandler):
            def log_message(self, format_string, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(self.root)))
        self.addCleanup(self.server.server_close)
        self.server.labs = {name: open_lab(self.root, name) for name in LABS}
        worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, payload=None):
        host = f"127.0.0.1:{self.server.server_port}"
        connection = HTTPConnection(host, timeout=20)
        try:
            connection.request(method, path, None if payload is None else json.dumps(payload),
                               {"Content-Type": "application/json", "Origin": f"http://{host}"})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_the_exercise_answers_below_its_own_name(self):
        with self.running():
            status, result = self.call("POST", "/api/metrics/run", REQUEST)
        self.assertEqual((status, len(result["project"]["current"]["summary"]["builds"])), (200, 4))
        status, view = self.call("GET", "/api/metrics")
        self.assertEqual((status, [project["id"] for project in view["projects"]]), (200, ["rewards-metrics"]))
        self.assertEqual(self.call("GET", "/api/metrics/progress"), (200, {"active": None}))
        self.assertEqual(self.call("POST", "/api/metrics/cancel", {}), (200, {"cancelled": False}))
        self.assertEqual(self.call("POST", "/api/metrics/run", {**REQUEST, "late_refund": "yes"})[0], 400)
        for name in ("ingestion", "warehouse", "release", "workspace"):  # The other exercises still answer.
            self.assertEqual(self.call("GET", f"/api/{name}")[0], 200)

    def test_a_missing_image_is_named(self):
        def missing(runtime):
            raise ValueError(f"Nobody has built the image {runtime.image} yet. Build it with: {runtime.build}")

        with patch("workspace_runner.container.pin", missing):
            status, result = self.call("POST", "/api/metrics/run", REQUEST)
        self.assertEqual(status, 400)
        self.assertIn("docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt", result["error"])


class EvidenceTest(LocalCase):
    def setUp(self):
        super().setUp()
        self.evidence = load_evidence()

    def test_recorded_evidence_is_complete_and_current(self):
        acceptance.validate_evidence(self.evidence)
        self.assertEqual(len(acceptance.outcome_table(acceptance.unpack(self.evidence))), 128)
        self.assertEqual(set(CHOICES), {*SURPRISES, "clock", "day", "refunds", "export"})
        self.assertNotRegex(json.dumps(self.evidence), r"/Users/|/home/|/Volumes/|/private/|/var/|/tmp/")
        # What is published comes from a commit that everybody can look at.
        self.assertIs(self.evidence["designs"][0]["attempt"]["manifest"]["code"]["dirty"], False)

    def test_the_stand_in_for_dbt_gives_the_recorded_output(self):
        """The tests of the checks replace dbt. These runs show that the replacement publishes what the containers have published."""
        plan = {"designs": [acceptance.PLAN["designs"][0], acceptance.PLAN["designs"][-1]], "histories": acceptance.PLAN["histories"][2:]}
        found = self.record(plan)
        for part, requests in plan.items():
            for request, run in zip(requests, found[part], strict=True):
                wanted = next(entry for entry in self.evidence[part] if entry["request"] == request)
                self.assertEqual(*(entry["attempt"]["manifest"]["output"]["digest"] for entry in (run, wanted)), request)

    def changed(self, change):
        """Change an unpacked copy, pack it and seal it again, so that no digest of the whole file can be what notices."""
        evidence = acceptance.unpack(json.loads(json.dumps(self.evidence)))
        change(evidence)
        return acceptance.sealed(acceptance.pack(json.loads(json.dumps({name: value for name, value in evidence.items() if name != "digest"}))))

    def test_an_empty_value_is_a_problem_and_breaks_nothing_off(self):
        """A changed project can report a row without numbers or without a day. The check has to name it like any other mistake."""
        evidence = acceptance.unpack(load_evidence())
        for part in ("designs", "histories"):
            report = evidence[part][0]["datasets"]["reports"][3]
            for table in ("cohort_day", "cohort_total"):
                row = report[table][0]
                nothing = {name: value if name in ("cohort_day", "day_number", "build") else None for name, value in row.items()}
                report[table] += [nothing, {**row, "cohort_day": None}]
        found = {name for name, problems in acceptance.assess(evidence).items() if problems}
        self.assertLessEqual({"both_reports_match_the_raw_rows", "late_refund_changes_only_the_day_of_its_award", "every_design_ends_as_predicted",
                              "every_wrong_report_is_noticed", "larger_feeds_are_right_after_every_build", "points_match_the_ingestion"}, found)

    def test_each_observation_matters_to_a_check(self):
        def build(e, step, part="designs", number=0):
            return e[part][number]["datasets"]["builds"][step]

        def report(e, step, part="designs", number=0):
            return e[part][number]["datasets"]["reports"][step]

        def file(e, step, clock="utc", export="replace", part="designs", number=0):
            return next(row for row in e[part][number]["datasets"]["exports"]
                        if (row["step"], row["clock"], row["export"]) == (step + 1, clock, export))

        def kept(e, table):
            """Find a table of the report that readers keep, beside its builds and in the last one of them."""
            datasets = e["blocked"][0]["datasets"]
            return [datasets[table], datasets["exports" if table == "differences" else "reports"][-1][table]]

        def rewrite(row, old, new):
            self.assertIn(old, row["text"])
            row["text"] = row["text"].replace(old, new, 1)

        late, line = 3, "2026-01-04,0,1,1,4,4,0,4\n"
        changes = {
            "older file in the story that readers keep": ("both_reports_agree", lambda e: file(e, late, "istanbul", part="blocked").update(
                text=file(e, 0, "istanbul", part="blocked")["text"])),
            "failed test in the story that readers keep": ("every_wrong", lambda e: build(e, 1, "blocked", 2)["failed_tests"].append("cohorts_add_up")),
            "file with other points": ("both_reports_agree", lambda e: rewrite(file(e, late), line, "2026-01-04,0,1,1,4,0,4,4\n")),
            "difference that nobody can see": ("both_reports_agree", lambda e: file(e, late)["differences"].append(
                {"cohort_day": "2026-01-04", "day_number": 0, "metric": "awards", "in_sql": 1, "in_file": 2})),
            "file that nobody can read": ("both_reports_agree", lambda e: file(e, late).update(text="nothing")),
            "missing file": ("every_run", lambda e: e["designs"][0]["datasets"]["exports"].remove(file(e, late))),
            "file that is there twice": ("every_run", lambda e: e["designs"][1]["datasets"]["exports"].append(file(e, late, number=1))),
            "design without files": ("every_run", lambda e: e["designs"][1]["datasets"]["exports"].clear()),
            "another build": ("every_run", lambda e: build(e, late).update(last_load=12)),
            "unsafe design that starts again": ("every_run", lambda e: build(e, 0, number=1).update(full_refresh=True)),
            "another number of a build": ("every_run", lambda e: build(e, 5, number=1).update(build=3)),
            "story of another choice": ("every_run", lambda e: build(e, 2, number=1).update(late_refund=False)),
            "report without a build": ("every_run", lambda e: e["designs"][2]["datasets"]["reports"].pop()),
            "both reports wrong": ("both_reports_match", lambda e: (rewrite(file(e, late), line, ""), report(e, late)["cohort_day"].pop(0))),
            "wrong total": ("both_reports_match", lambda e: report(e, late)["cohort_total"][0].update(players=2)),
            "wrong ratio": ("both_reports_match", lambda e: report(e, late)["cohort_total"][1].update(net_points_per_player=15.5)),
            "refund that does not count": ("both_reports_match", lambda e: report(e, late)["refund"][0].update(state="no award")),
            "row of an older build": ("both_reports_match", lambda e: report(e, late)["cohort_day"][0].update(build=3)),
            "refund that changes another day": ("late_refund", lambda e: report(e, late)["cohort_day"][1].update(net_points=2)),
            "refund that counts more in two parts": ("late_refund", lambda e: report(e, 7)["cohort_day"][4].update(refunded_points=6)),
            "clock that changes a file": ("days_do_not", lambda e: file(e, 5, "kolkata", part="histories").update(text="other")),
            "clock that changes SQL": ("days_do_not", lambda e: report(e, 0, "histories", 3)["cohort_day"][0].update(cohort_day="2026-01-09")),
            "clock that changes the totals of SQL": ("days_do_not", lambda e: report(e, 0, "histories", 3)["cohort_total"].pop()),
            "failed test on the unsafe clock": ("every_wrong", lambda e: build(e, 0, "histories", 3)["failed_tests"].append("cohorts_add_up")),
            "refund that came one second later": ("every_run", lambda e: build(e, late, number=6)["refunds"][0].__setitem__(1, "0123456789ab")),
            "clocks that are all the same": ("days_do_not", lambda e: [
                row.update(text=file(e, 0, "utc", part="histories", number=3)["text"]) for row in e["histories"][3]["datasets"]["exports"]]),
            "missing clock": ("every_run", lambda e: file(e, 5, "kolkata", part="histories").update(clock="utc")),
            "unsafe design that is right": ("every_design", lambda e: e["designs"][1]["datasets"].update(reports=e["designs"][0]["datasets"]["reports"])),
            "unsafe file that is right": ("every_design", lambda e: file(e, late, "istanbul", number=4).update(text=file(e, late, number=4)["text"])),
            "file that hides points below zero": ("every_design", lambda e: rewrite(file(e, late, number=1), "2026-01-04,4,1,1,2,4,-2,4", "2026-01-04,4,1,1,2,4,0,4")),
            "file of another month": ("every_design", lambda e: file(e, late, export="append").update(
                text=file(e, late, export="append")["text"].replace("2026-01-", "2026-02-"))),
            "totals of another year": ("every_design", lambda e: report(e, late, number=1)["cohort_total"][0].update(cohort_day="2025-01-04")),
            "unsafe design without totals": ("every_design", lambda e: report(e, late, number=1)["cohort_total"].clear()),
            "unsafe design without refunds": ("every_design", lambda e: report(e, 2, number=1)["refund"].clear()),
            "older file that is not as on paper": ("every_design", lambda e: rewrite(file(e, 1, number=1), "2026-01-05,0,2,3,22", "2026-01-05,0,2,4,22")),
            "total that nobody compares": ("reconciliation", lambda e: report(e, late, number=1)["cohort_total"][0].update(net_points=9)),
            "difference without a name": ("reconciliation", lambda e: file(e, late, export="append")["differences"].pop()),
            "wrong value beside a name": ("reconciliation", lambda e: file(e, late, export="append")["differences"][0].update(in_sql=99)),
            "test that did not fail": ("every_wrong", lambda e: build(e, late, number=1)["failed_tests"].pop()),
            "test that blames a right report": ("every_wrong", lambda e: build(e, late)["failed_tests"].append("cohorts_add_up")),
            "test that did not run": ("every_wrong", lambda e: build(e, late).update(tests=26)),
            "wrong report of a larger feed": ("larger_feeds", lambda e: report(e, 5, "histories")["cohort_day"][0].update(players=99)),
            "wrong file of a larger feed": ("larger_feeds", lambda e: [
                row.update(text=row["text"].replace(",1,", ",2,", 1)) for row in e["histories"][0]["datasets"]["exports"] if row["step"] == 6]),
            "another history": ("every_run", lambda e: build(e, 5, "histories").update(first_load=2)),
            "other rows of a larger feed": ("larger_feeds", lambda e: e["histories"][0]["attempt"]["manifest"]["input"]["files"].update(
                {REFUNDS: "sha256:" + "0" * 64})),
            "points that nobody has counted": ("points_match", lambda e: report(e, 5, "histories")["cohort_total"][0].update(gross_points=1)),
            "order that matters": ("order_and", lambda e: report(e, late, "repeats")["cohort_day"][0].update(players=9)),
            "same order": ("order_and", lambda e: build(e, late, "repeats").update(refunds=build(e, late)["refunds"])),
            "another raw row": ("every_run", lambda e: build(e, late, "repeats")["pages"][0].__setitem__(1, "another")),
            "raw row that was lost": ("every_run", lambda e: [build(e, late, part)["pages"].pop() for part in ("designs", "repeats")]),
            "job that started once": ("every_run", lambda e: file(e, late, part="repeats").update(starts=1)),
            "published failure": ("problem_publishes", lambda e: e["blocked"][0].update(after="run-other")),
            "readers without a snapshot": ("problem_publishes", lambda e: e["blocked"][0].update(after=None)),
            "failure without a word": ("problem_publishes", lambda e: e["blocked"][1]["said"].clear()),
            "failure for another reason": ("problem_publishes", lambda e: e["blocked"][0].update(said=["KeyError: 4"])),
            "failure at another build": ("problem_publishes", lambda e: e["blocked"][2].update(said=[
                "RuntimeError: Build 1 is not published, because the file and the SQL report differ in 2 numbers."])),
            "wrong report that readers keep": ("problem_publishes", lambda e: [
                rows[0].update(net_points=12) for rows in kept(e, "cohort_total")]),
            "failure of a program that somebody has killed": ("problem_publishes", lambda e: e["blocked"][0]["attempt"].update(reason="The program exited with status 137.")),
            "other words before the sentence": ("problem_publishes", lambda e: e["blocked"][0].update(said=["All is well: " + e["blocked"][0]["said"][0]])),
            "another build in the files of the unsafe clocks": ("days_do_not", lambda e: [
                row.update(text=row["text"].replace(",1\n", ",0\n")) for row in e["histories"][3]["datasets"]["exports"]]),
            "failure without a failure": ("problem_publishes", lambda e: e["blocked"][0]["attempt"].update(reason="The program exited with status 0.")),
            "two reasons at once": ("problem_publishes", lambda e: e["blocked"][0]["said"].insert(0, "Build 99 failed.")),
            "differences of another file": ("every_run", lambda e: e["stories"][0]["datasets"]["differences"].pop()),
            "table that nobody expects": ("every_run", lambda e: e["designs"][0]["datasets"].update(differences=[])),
            "another last report": ("every_run", lambda e: e["stories"][0]["datasets"]["refund"].pop()),
            "story on another computer": ("every_run", lambda e: [file.update(clock="istanbul") for file in e["stories"][1]["datasets"]["exports"]]),
            "older report that readers keep": ("problem_publishes", lambda e: [rows[0].update(build=999) for rows in kept(e, "cohort_day")]),
            "difference that readers keep": ("problem_publishes", lambda e: [rows.append({"metric": "awards"}) for rows in kept(e, "differences")]),
            "report that readers find in one place only": ("every_run", lambda e: kept(e, "cohort_total")[0][0].update(net_points=12)),
        }
        self.assertEqual({next(check.__name__ for check in acceptance.CHECKS if check.__name__.startswith(name))
                          for name, _ in changes.values()}, {check.__name__ for check in acceptance.CHECKS})
        for name, (check, change) in changes.items():
            with self.subTest(change=name):
                found = acceptance.assess(acceptance.unpack(self.changed(change)))
                failed = [name for name, problems in found.items() if problems]
                self.assertTrue(any(name.startswith(check) for name in failed), failed)

    def test_records_that_do_not_fit_together_block_the_build(self):
        # Trust the recorded code here, so that each change below must be found on its own.
        manifest = self.evidence["designs"][0]["attempt"]["manifest"]
        self.enterContext(patch.object(runs, "RUNNER_DIGEST", manifest["code"]["runner_digest"]))
        self.enterContext(patch.object(acceptance, "HOST_DIGEST", self.evidence["host"]["code"]))
        self.enterContext(patch.object(acceptance, "source_digests", lambda files: (
            manifest["input"]["files"], manifest["code"]["digest"])))
        acceptance.validate_evidence(self.evidence)
        record = lambda e: e["designs"][4]["attempt"]["manifest"]
        other = "sha256:" + "0" * 64

        def swap(evidence):
            first, second = evidence["designs"][:2]
            first["attempt"], second["attempt"] = second["attempt"], first["attempt"]

        def exchange(evidence):
            first, second = evidence["designs"][0]["attempt"]["manifest"], evidence["blocked"][-1]["attempt"]["manifest"]
            first["run_id"], second["run_id"] = second["run_id"], first["run_id"]

        def earlier(manifest, **span):
            """Move a run into the past, as if it came from another recording. Its ID holds the time as well."""
            times = manifest["timestamps"]
            for name, text in times.items():
                times[name] = f"{acceptance.moment(text) - timedelta(**span):%Y-%m-%dT%H:%M:%S.%fZ}"
            _, _, end = manifest["run_id"].split("-")
            manifest["run_id"] = f"run-{re.sub('[-:.]', '', times['created'])}-{end}"

        changes = {
            "missing design": lambda e: e["designs"].pop(), "missing history": lambda e: e["histories"].pop(),
            "another request": lambda e: e["histories"][0]["request"].update(seed=9),
            "true instead of 1": lambda e: e["histories"][0]["request"].update(seed=True),
            "older checks": lambda e: e["host"].update(code=other),
            "another runner": lambda e: record(e)["code"].update(runner_digest=other),
            "another program": lambda e: e["blocked"][0]["attempt"]["manifest"]["code"].update(digest=other),
            "another version of dbt": lambda e: record(e)["dependencies"]["packages"].update({"dbt-core": "1.0.0"}),
            "leftover container": lambda e: e["histories"][0]["attempt"]["cleanup"].update(container_removed=False),
            "swapped runs": swap,
            "one run for two requests": lambda e: record(e).update(run_id=e["designs"][1]["attempt"]["manifest"]["run_id"]),
            "another seed": lambda e: record(e).update(seed=7),
            "remark that no run has made": lambda e: e.update(remark="All is well."),
            "remark about the computer": lambda e: e["host"].update(remark="All is well."),
            "remark beside a run": lambda e: e["designs"][4].update(remark="All is well."),
            "table that no run publishes": lambda e: e["designs"][4]["datasets"].update(remarks=[]),
            "remark about an attempt": lambda e: e["blocked"][0]["before"].update(remark="All is well."),
            "successful failure": lambda e: e["blocked"][0].update(attempt=e["repeats"][0]["attempt"]),
            "another output": lambda e: record(e)["output"].update(digest=other),
            "changed row": lambda e: e["designs"][4]["datasets"]["builds"][5].update(tests=99),
            "additional row": lambda e: e["histories"][1]["datasets"]["builds"].append({"step": 99}),
            "changed row that readers keep": lambda e: e["blocked"][0]["datasets"]["cohort_day"][0].update(net_points=9),
            "no list of files": lambda e: record(e)["output"]["files"].clear(),
            "another image": lambda e: [run["attempt"]["manifest"]["dependencies"].update(image="wrong@sha256:") for part in acceptance.PLAN for run in e[part]],
            "run of another commit": lambda e: record(e)["code"].update(revision="0" * 40),
            "run on another computer": lambda e: record(e)["dependencies"].update(machine="another"),
            "run with more memory": lambda e: record(e)["limits"].update(memory_mb=1024),
            "failure in another project": lambda e: e["blocked"][0]["attempt"]["manifest"].update(project_id="another"),
            "failure before the right report": lambda e: e["blocked"][1]["attempt"]["manifest"]["timestamps"].update(created="2020-01-01T00:00:00.000000Z"),
            "end before the beginning": lambda e: record(e)["timestamps"].update(finished="2020-01-01T00:00:00.000000Z"),
            "end after the evidence was written": lambda e: e.update(generated_utc="2020-01-01T00:00:00.000000Z"),
            "evidence without a time": lambda e: e.pop("generated_utc"),
            "evidence from the future": lambda e: e.update(generated_utc="2099-01-01T00:00:00.000000Z"),
            "run that waited for years": lambda e: record(e)["timestamps"].update(created="2020-01-01T00:00:00.000000Z"),
            "run of an older recording": lambda e: earlier(record(e), hours=4),
            "run of a recording a few minutes before": lambda e: earlier(e["designs"][0]["attempt"]["manifest"], minutes=9),
            "run that has the ID of another one": exchange,
            "run ID of a day that does not exist": lambda e: record(e).update(run_id="run-20260230T090405123456Z-0a1b2c3d"),
            "evidence of a day that does not exist": lambda e: e.update(generated_utc="2026-13-45T28:63:92.000000Z"),
            "time in another form": lambda e: e.update(generated_utc="2099-1-1T0:0:0.0Z"),
            "run on a day that does not exist": lambda e: record(e)["timestamps"].update(created="2026-02-30T00:00:00.000000Z"),
            "runs without a commit": lambda e: [run[name]["manifest"]["code"].update(revision=None, dirty=None)
                                                for part in acceptance.PLAN for run in e[part] for name in ("before", "attempt") if name in run],
            "two runs of one project": lambda e: record(e).update(project_id=e["designs"][1]["attempt"]["manifest"]["project_id"]),
            "seed that is there twice": lambda e: (record(e).update(seed=888), record(e)["parameters"].update(seed=42)),
            "success with a reason to fail": lambda e: e["designs"][4]["attempt"].update(reason="Something went wrong."),
            "one instead of true": lambda e: record(e)["parameters"].update(split_refund=1),
            "one instead of true in the cleanup": lambda e: e["designs"][4]["attempt"]["cleanup"].update(container_removed=1),
            "unsafe run before the failure": lambda e: e["blocked"][0]["before"]["manifest"]["parameters"].update(export="append"),
            "leftover before the failure": lambda e: e["blocked"][1]["before"]["cleanup"].update(container_removed=False),
            "failure that stands for the run before it": lambda e: e["blocked"][0].update(before=e["blocked"][1]["before"]),
        }
        for name, change in changes.items():
            with self.subTest(change=name), self.assertRaises(ValueError):
                acceptance.validate_evidence(self.changed(change))
        with self.assertRaisesRegex(ValueError, "no run refers to"):
            acceptance.validate_evidence(acceptance.sealed({**self.evidence, "pool": [*self.evidence["pool"], {"remark": "All is well."}]}))
        self.evidence["pool"][0] = "something else"
        with self.assertRaisesRegex(ValueError, "edited"):
            acceptance.validate_evidence(self.evidence)

    def test_a_missing_image_is_named_by_the_check(self):
        docker = FakeDocker(self, state="exited 1", create_error="No such image")
        (docker.state / "docker.py").write_text("import sys; sys.exit('No such image' if sys.argv[1] == 'image' else 0)\n")
        result = subprocess.run([sys.executable, "-m", "metrics.acceptance"], cwd=ROOT, timeout=60,
                                env={**docker.environment, "DOCKER_HOST": "unix:///fake.sock"}, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_an_error_in_a_calculation_ends_the_command_with_one_sentence(self):
        for error in (KeyError("cohort_day"), TypeError("no number"), ZeroDivisionError("division by zero")):
            with (self.subTest(error=error), patch.object(acceptance, "record", side_effect=error), patch("workspace_runner.container.pin"),
                  patch.object(sys, "argv", ["acceptance"]), self.assertRaises(SystemExit) as stop):
                acceptance.main()
            self.assertEqual(stop.exception.code, f"The check could not finish, because a run published something else. {type(error).__name__}: {error}")

    def test_failed_checks_are_named_and_write_no_evidence(self):
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / "evidence.json"
        for change, name, sentence, others in (
                (lambda e: e["blocked"][0].update(after="run-other"), "problem_publishes_nothing", "readers saw another snapshot after the failed run", 11),
                # Nobody has judged the other checks then, so none of them may say that it has passed.
                (lambda e: e["designs"][3]["datasets"]["exports"].clear(), "every_run_is_complete", "a file is missing", 0)):
            out, err = io.StringIO(), io.StringIO()
            with (self.subTest(check=name), patch.object(acceptance, "record", return_value=self.changed(change)), patch("workspace_runner.container.pin"),
                  patch.object(sys, "argv", ["acceptance", "--output", str(target)]),
                  contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop):
                acceptance.main()
            self.assertEqual(stop.exception.code, 1)
            self.assertIn(f"FAIL  {name}", out.getvalue())
            self.assertEqual(out.getvalue().count("PASS"), others)
            self.assertIn(sentence, err.getvalue())
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
