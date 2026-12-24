"""Check the warehouse exercise behind the page, its loopback API, its questions and the recorded evidence."""

import contextlib
import functools
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from argparse import Namespace
from datetime import date
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import duckdb

from ingestion.reconcile import deliveries
from lakehouse.runner.server import LABS, NotebookHandler, open_lab
from tests.test_warehouse_reconcile import keyed
from tests.warehouse_support import LocalCase, file_of, recorded
from tests.workspace_support import ROOT, FakeDocker, complete, guest
from warehouse import acceptance
from warehouse.lab import CHOICES, MOVES, SURPRISES, WarehouseLab, calendar, project_files, questions, raw_rows
from warehouse.larger_feed import larger_input
from warehouse.reconcile import CALENDAR, audit, expected, strayed
from workspace_runner import container, runs
from workspace_runner.__main__ import perform

SAFE = {**dict.fromkeys(SURPRISES, True), "awards": "replace_players", "versions": "rebuild"}
REQUEST = {"project": "rewards-warehouse", "cancel_after_rows": 0, **SAFE}


def load_evidence():
    return json.loads((ROOT / "docs/evidence/warehouse.json").read_text())


class LabCase(LocalCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.lab = WarehouseLab(self.root)

    @contextlib.contextmanager
    def running(self, runner=recorded):
        real = runs.execute
        with patch("workspace_runner.runs.execute", lambda project, **options: real(project, runner=runner, **options)):
            yield


class LabTest(LabCase):
    def test_a_choice_runs_and_is_judged_by_its_own_raw_rows(self):
        with self.running():
            safe = self.lab.run(REQUEST)["project"]
            wrong = self.lab.run({**REQUEST, "awards": "merge", "late_award": False})["project"]
        verdict = safe["current"]["summary"]
        self.assertEqual((verdict["differ"], verdict["backfill"]["wrong"], safe["errors"]), ([], [], {}))
        self.assertEqual(set(verdict["files"]), set(project_files()))
        verdict = wrong["current"]["summary"]
        self.assertEqual(verdict["backfill"], {"versions": [], "keys": ["A"], "totals": ["player 5", "teams"],
                                               "wrong": ["fct_award", "team_points"]})
        self.assertEqual(wrong["parameters"]["late_award"], False)

    def test_edited_raw_rows_change_what_is_expected(self):
        project = self.lab.workspace.project("rewards-warehouse")
        moves = [{**move, "team": "Yak"} if move["move_id"] == "M5" else move
                 for move in raw_rows(project_files(), SAFE)[1]]
        project.write(MOVES, file_of(moves))
        with self.running():  # The rows are those of the original project, so they are wrong now.
            verdict = self.lab.run(REQUEST)["project"]["current"]["summary"]
        self.assertEqual((verdict["differ"], verdict["backfill"]["wrong"]), ([], ["dim_player", "fct_award", "team_points"]))
        self.assertIn("Yak", {row["team"] for row in verdict["expected"]})

    def test_a_project_is_judged_by_its_own_calendar(self):
        project = self.lab.workspace.project("rewards-warehouse")
        settings = project.read("dbt_project.yml")
        self.assertIn(b'calendar_end: "2026-02-01"', settings)
        project.write("dbt_project.yml", settings.replace(b'calendar_end: "2026-02-01"', b"calendar_end: 2026-03-01"))
        with self.running():  # The recorded rows end in January, so a calendar until February misses 28 days.
            verdict = self.lab.run(REQUEST)["project"]["current"]["summary"]
        self.assertEqual(verdict["backfill"]["wrong"], ["dim_date"])
        nobody = (None, None)
        self.assertEqual(calendar(project_files(), nobody), CALENDAR)
        for text, days in {'"calendar_start": 2026-1-5\n  "calendar_end": \'2026-03-01\'': (date(2026, 1, 5), date(2026, 3, 1)),
                           "vars: {calendar_end: 2026-03-01}  # calendar_start: 2025-01-01": (None, date(2026, 3, 1)),
                           "vars: {first_day: 2026-01-01}": nobody}.items():
            self.assertEqual(calendar({"dbt_project.yml": text.encode()}, nobody), days, text)

    def test_projects_get_the_limits_and_the_image_that_dbt_needs(self):
        project = self.lab.workspace.project("rewards-warehouse")
        self.assertEqual(project.limits, {"memory_mb": 512, "cpu_percent": 100, "pids": 64, "timeout_seconds": 120})
        self.assertIs(container.choose_runtime(project.files()), container.RUNTIMES["dbt"])
        command = Namespace(root=self.lab.workspace.root, command="runs", project=project.id)
        for reopen in (self.lab.view, functools.partial(perform, command)):
            (project.path / "project.json").unlink()  # The message about a damaged file advises this.
            reopen()
            self.assertEqual(project.limits, self.lab.limits)

    def test_a_learner_can_add_models_and_tests(self):
        project = self.lab.workspace.project("rewards-warehouse")
        for number in range(8):
            project.write(f"models/own_{number}.sql", b"select 1 as one\n")
            project.write(f"tests/own_{number}.sql", b"select 1 where false\n")
        with self.running():
            self.assertEqual(self.lab.run(REQUEST)["project"]["errors"], {})

    def test_only_listed_choices_are_accepted(self):
        for change in ({"awards": "insert"}, {"versions": None}, {"late_move": 1}, {"project": "rewards-a"}, {"mode": "story"}):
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
            status, result = self.call("POST", "/api/warehouse/run", REQUEST)
        self.assertEqual((status, result["project"]["current"]["summary"]["differ"]), (200, []))
        status, view = self.call("GET", "/api/warehouse")
        self.assertEqual((status, [project["id"] for project in view["projects"]]), (200, ["rewards-warehouse"]))
        self.assertEqual(self.call("GET", "/api/warehouse/progress"), (200, {"active": None}))
        self.assertEqual(self.call("POST", "/api/warehouse/cancel", {}), (200, {"cancelled": False}))
        self.assertEqual(self.call("POST", "/api/warehouse/run", {**REQUEST, "late_move": "yes"})[0], 400)
        for name in ("ingestion", "workspace"):  # The other exercises still answer.
            self.assertEqual(self.call("GET", f"/api/{name}")[0], 200)

    def test_a_missing_image_is_named(self):
        def missing(runtime):
            raise ValueError(f"Nobody has built the image {runtime.image} yet. Build it with: {runtime.build}")

        with patch("workspace_runner.container.pin", missing):
            status, result = self.call("POST", "/api/warehouse/run", REQUEST)
        self.assertEqual(status, 400)
        self.assertIn("docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt", result["error"])
        self.assertEqual(self.call("GET", "/api/warehouse")[1]["projects"][0]["runs"], [])


class QuestionTest(unittest.TestCase):
    """The page offers these queries, so they must find what the check finds."""

    TYPES = {"player": "INTEGER", "points": "BIGINT", "load": "INTEGER", "build": "INTEGER", "valid_from": "TIMESTAMP",
             "valid_to": "TIMESTAMP", "event_time": "TIMESTAMP", "moved_at": "TIMESTAMP"}

    def ask(self, backfill, refresh, pages, moves):
        raw = {"delivery": deliveries(pages), "move": moves}
        with duckdb.connect() as db:
            for schema, tables in {"backfill": backfill, "refresh": refresh, "ingestion": raw}.items():
                db.execute(f"CREATE SCHEMA {schema}")
                for name, rows in tables.items():
                    columns = list(rows[0]) if rows else ["player", "points"]
                    db.execute(f"CREATE TABLE {schema}.{name} ({', '.join(f'{c} {self.TYPES.get(c, 'VARCHAR')}' for c in columns)})")
                    for row in rows:
                        db.execute(f"INSERT INTO {schema}.{name} VALUES ({', '.join('?' * len(columns))})",
                                   [value.rstrip("Z") if isinstance(value, str) and value.endswith("Z") else value for value in row.values()])
            return [db.execute(query).fetchall() for query in questions().values()]

    def test_they_find_what_the_check_finds(self):
        evidence = acceptance.unpack(load_evidence())
        noticed = [0] * 5
        for settings, _, tables, verdict in acceptance.cases(evidence):
            if settings["late_award"] != settings["contradiction"]:
                continue  # Half of the choices are enough here.
            pages, moves = raw_rows(project_files(), settings)
            holds, follow, moved, fit, totals, teams = self.ask(*tables, pages, moves)
            found = audit(tables[0], pages, moves)
            with self.subTest(settings=acceptance.named(settings)):
                self.assertEqual(bool(holds), "fct_award" in verdict["differ"])
                self.assertEqual({row[0] for row in follow + moved}, set(found["versions"]))
                self.assertEqual({row[0] for row in moved}, strayed(tables[0], moves))
                self.assertEqual(sorted(row[0] for row in fit), found["keys"])
                self.assertEqual([f"player {row[0]}" for row in totals], [name for name in found["totals"] if name != "teams"])
                self.assertEqual(sum(row[2] for row in teams), sum(row["points"] for row in tables[1]["fct_award"]))
            noticed = [count + bool(answer) for count, answer in zip(noticed, (holds, follow, moved, fit, totals))]
        self.assertTrue(all(noticed), noticed)

    def test_they_blame_nothing_in_the_right_tables_of_a_larger_feed(self):
        """Its moves and events contradict themselves in every field, and such an ID counts for nothing."""
        for request in acceptance.PLAN["histories"]:
            pages, moves = larger_input(request["seed"])
            right = keyed(expected(pages, moves))
            self.assertEqual(self.ask(right, right, pages, moves)[:5], [[]] * 5, request)

    def test_a_version_without_an_end_is_no_blind_spot(self):
        pages, moves = raw_rows(project_files(), SAFE)
        right = keyed(expected(pages, moves))
        state = json.loads(json.dumps(right))
        for version in state["dim_player"]:
            if version["team"] == "Owl":
                version["valid_to"] = None
        _, follow, _, fit, _, _ = self.ask(state, right, pages, moves)
        found = audit(state, pages, moves)
        self.assertEqual(({row[0] for row in follow}, sorted(row[0] for row in fit)), (set(found["versions"]), found["keys"]))
        self.assertEqual((found["versions"], found["keys"]), ([2, 5, 7], ["B", "D", "E"]))

    def test_a_difference_in_any_field_is_a_contradiction(self):
        _, _, tables, _ = next(acceptance.cases(acceptance.unpack(load_evidence()), **SAFE))
        pages, moves = raw_rows(project_files(), SAFE)
        page = json.loads(pages[0]["body"])
        page["deliveries"][0]["source_partition"] += 1
        pages.append({"load": 9, "cursor": "after-8", "body": json.dumps(page)})
        self.assertEqual([row[0] for row in self.ask(*tables, pages, moves)[4]], [7])
        self.assertEqual(audit(tables[0], pages, moves)["totals"], ["player 7", "teams"])


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.evidence = load_evidence()

    def test_recorded_evidence_is_complete_and_current(self):
        acceptance.validate_evidence(self.evidence)
        self.assertEqual({name for design in self.evidence["designs"] for name in design["request"]}, {"mode", "awards", "versions"})
        self.assertEqual(len(self.evidence["designs"]) * len(acceptance.CASES), 96)
        self.assertEqual(set(CHOICES), {*SURPRISES, "awards", "versions"})
        self.assertNotRegex(json.dumps(self.evidence), r"/Users/|/home/|/Volumes/|/private/|/var/|/tmp/")

    def changed(self, change):
        """Change an unpacked copy, pack it and seal it again, so that no digest of the whole file can be what notices."""
        evidence = acceptance.unpack(json.loads(json.dumps(self.evidence)))
        change(evidence)
        return acceptance.sealed(acceptance.pack(json.loads(json.dumps(evidence))))

    def test_each_observation_matters_to_a_check(self):
        other = "sha256:" + "0" * 64
        safe, merge = lambda e: e["designs"][0], lambda e: e["designs"][3]
        history, build = lambda e: e["histories"][0], lambda e: next(b for b in e["histories"][0]["builds"] if "audit" in b)
        killed = lambda e: next(b for b in e["histories"][0]["builds"] if b["killed_before"])
        kill = lambda e, number: [kill for part in e["kills"] for kill in part["kills"]][number]
        changes = {
            "award that only the refresh holds": ("full_refresh", lambda e: safe(e)["tables"][2]["fct_award"].pop()),
            "other points in both builds": ("full_refresh", lambda e: [
                state["fct_award"][0].update(points=9) for state in safe(e)["tables"][2:4]]),
            "gap between two versions": ("versions_follow", lambda e: safe(e)["verdicts"][0]["backfill"].update(versions=[7])),
            "larger feed that nobody has judged": ("totals_match", lambda e: build(e).pop("audit")),
            "gap in a larger feed": ("versions_follow", lambda e: build(e)["audit"].update(versions=[7])),
            "wrong key in a larger feed": ("awards_have", lambda e: build(e)["audit"].update(keys=["A"])),
            "wrong total in a larger feed": ("totals_match", lambda e: build(e)["audit"].update(totals=["teams"])),
            "award that the ingestion stage does not know": ("totals_match", lambda e: e["ingestion"][0]["datasets"]["awards"].pop()),
            "other pages": ("input_comes", lambda e: safe(e)["attempt"]["manifest"]["input"]["files"].update(
                {"input/raw_pages.jsonl": other})),
            "unsafe design that is right": ("every_design", lambda e: merge(e)["tables"].__setitem__(2, safe(e)["tables"][2])),
            "wrong warehouse that nobody notices": ("every_wrong", lambda e: merge(e)["verdicts"][0]["backfill"].update(keys=[], totals=[])),
            "right warehouse that is blamed": ("every_wrong", lambda e: safe(e)["verdicts"][0]["refresh"].update(keys=["A"])),
            "test that did not run": ("every_wrong", lambda e: safe(e)["builds"][3].update(tests=14)),
            "test that did not fail": ("every_wrong", lambda e: merge(e)["builds"][2]["failed_tests"].pop()),
            "other state in a larger feed": ("larger_feeds", lambda e: build(e).update(digest=other)),
            "test that failed for no reason": ("larger_feeds", lambda e: build(e).update(failed_tests=["unique"])),
            "kill that did not happen": ("larger_feeds", lambda e: killed(e).update(exit_status=0)),
            "half a table": ("larger_feeds", lambda e: killed(e).update(mixed=["fct_award"])),
            "new keys after a refresh": ("larger_feeds", lambda e: history(e).update(same_keys=["dim_player"])),
            "another history": ("larger_feeds", lambda e: history(e)["builds"].pop()),
            "tables that no build has left": ("larger_feeds", lambda e: history(e).update(published=["fct_award"])),
            "no decoys": ("builds_touch", lambda e: build(e).update(offered=False)),
            "row of a player without news": ("builds_touch", lambda e: build(e).update(disturbed=["fct_award"])),
            "nobody without news": ("builds_touch", lambda e: [b.update(quiet_rows=0) for b in history(e)["builds"]]),
            "row that no build has signed": ("builds_touch", lambda e: safe(e)["tables"][3]["dim_player"][0].update(build=3)),
            "unsigned row in a larger feed": ("builds_touch", lambda e: build(e).update(unsigned=["dim_player"])),
            "no kill at all": ("killed_builds", lambda e: [part.update(kills=[]) for part in e["kills"]]),
            "skipped kill": ("killed_builds", lambda e: e["kills"][0]["kills"].pop(3)),
            "kill that was not repaired": ("killed_builds", lambda e: kill(e, 20).update(repeated=other)),
            "table that a kill cut in half": ("killed_builds", lambda e: kill(e, 20)["tables"].update(fct_award="mixed")),
            "kills that end too early": ("killed_builds", lambda e: e["kills"].pop()),
            "published failure": ("failed_test", lambda e: e["blocked"][0].update(after="run-other")),
            "failure for another reason": ("failed_test", lambda e: e["blocked"][0]["errors"].clear()),
            "order that matters": ("order_of", lambda e: e["repeats"][0]["digests"].__setitem__(2, other)),
            "same order": ("order_of", lambda e: e["repeats"][0]["builds"].__setitem__(0, safe(e)["builds"][0])),
            "network": ("dbt_runs", lambda e: e["isolation"][0]["seen"].update(network="allowed")),
            "data of a neighbour": ("dbt_runs", lambda e: e["isolation"][0].update(other_marker_found=True)),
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

        changes = {
            "missing design": lambda e: e["designs"].pop(), "missing history": lambda e: e["histories"].pop(),
            "another request": lambda e: e["histories"][0]["request"].update(seed=9),
            "older checks": lambda e: e["host"].update(code=other),
            "another runner": lambda e: record(e)["code"].update(runner_digest=other),
            "another program": lambda e: e["kills"][0]["attempt"]["manifest"]["code"].update(digest=other),
            "another version of dbt": lambda e: record(e)["dependencies"]["packages"].update({"dbt-core": "1.0.0"}),
            "leftover container": lambda e: e["kills"][0]["attempt"]["cleanup"].update(container_removed=False),
            "swapped runs": swap,
            "one run for two requests": lambda e: record(e).update(
                run_id=e["designs"][1]["attempt"]["manifest"]["run_id"]),
            "another seed": lambda e: record(e).update(seed=7),
            "successful failure": lambda e: e["blocked"][0].update(attempt=e["repeats"][0]["attempt"]),
            "another output": lambda e: record(e)["output"].update(digest=other),
            "changed row": lambda e: e["designs"][4]["tables"][5]["dim_player"][0].update(build=9),
            "missing verdict": lambda e: e["designs"][3]["verdicts"].pop(),
            "missing tables": lambda e: e["designs"][3]["tables"].pop(),
            "changed verdict": lambda e: e["designs"][3]["verdicts"][1]["backfill"].update(wrong=["dim_player"]),
        }
        for name, change in changes.items():
            with self.subTest(change=name), self.assertRaises(ValueError):
                acceptance.validate_evidence(self.changed(change))
        self.evidence["kills"][0]["kills"][0]["kill"] = 9999
        with self.assertRaisesRegex(ValueError, "edited"):
            acceptance.validate_evidence(self.evidence)

    def test_a_missing_image_is_named_by_the_check(self):
        docker = FakeDocker(self, state="exited 1", create_error="No such image")
        (docker.state / "docker.py").write_text("import sys; sys.exit('No such image' if sys.argv[1] == 'image' else 0)\n")
        result = subprocess.run([sys.executable, "-m", "warehouse.acceptance"], cwd=ROOT, timeout=60,
                                env={**docker.environment, "DOCKER_HOST": "unix:///fake.sock"}, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_failed_checks_are_named_and_write_no_evidence(self):
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / "evidence.json"
        changed = self.changed(lambda e: e["blocked"][0].update(after="run-other"))
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(acceptance, "record", return_value=changed), patch("workspace_runner.container.pin"),
              patch.object(sys, "argv", ["acceptance", "--output", str(target)]),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop):
            acceptance.main()
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("FAIL  failed_test_publishes_nothing", out.getvalue())
        self.assertIn("Readers saw another snapshot after the failed run.", err.getvalue())
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
