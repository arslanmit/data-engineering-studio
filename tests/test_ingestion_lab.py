"""Check the ingestion exercise behind the page, its loopback API and the recorded evidence."""

import contextlib
import functools
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from ingestion import acceptance
from ingestion.lab import CHOICES, IngestionLab, project_files
from ingestion.reconcile import judge, refresh
from lakehouse.runner.server import LABS, NotebookHandler, open_lab
from tests.ingestion_support import FEED, LocalCase, local
from tests.workspace_support import ROOT, FakeDocker, complete, guest
from workspace_runner import runs

REQUEST = {"project": "rewards-ingestion", "cancel_after_rows": 0, "rate_limit": False, "repeated_page": True,
           "crash": True, "save_cursor": "after_data", "dedupe_key": "event_id"}


class LabCase(LocalCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.lab = IngestionLab(self.root)

    @contextlib.contextmanager
    def running(self, runner=local):
        real = runs.execute
        with patch("workspace_runner.runs.execute",
                   lambda project, **options: real(project, runner=runner, **options)):
            yield


class LabTest(LabCase):
    def test_a_choice_runs_and_is_judged_against_its_own_feed(self):
        with self.running():
            safe = self.lab.run(REQUEST)["project"]
            lost = self.lab.run({**REQUEST, "save_cursor": "before_data"})["project"]
        self.assertEqual((safe["current"]["summary"]["exactly_once"], safe["errors"]), (True, {}))
        self.assertEqual(safe["current"]["summary"]["feed"], FEED)
        self.assertEqual(set(safe["current"]["summary"]["files"]), project_files().keys() - {"input/deliveries.jsonl"})
        self.assertEqual((lost["current"]["summary"]["missing"], lost["parameters"]["save_cursor"]), (["C"], "before_data"))
        self.assertEqual({entry["event"] for entry in lost["current"]["datasets"]["timeline"]},
                         {"ready", "started", "start", "answer", "received", "saved", "commit", "next", "ended", "found", "finish"})

    def test_an_empty_feed_is_a_feed(self):
        self.lab.workspace.project("rewards-ingestion").write("input/deliveries.jsonl", b"")
        with self.running():
            summary = self.lab.run(REQUEST)["project"]["current"]["summary"]
        self.assertEqual((summary["exactly_once"], summary["different"], summary["observed"]["awards"]), (True, [], 0))

    def test_the_verdict_names_what_differs(self):
        changes = {
            "nothing": (lambda rows: None, {}),
            "a lost award": (lambda rows: rows["awards"].remove(rows["awards"][0]), {"missing": 1, "different": ["awards"]}),
            "a wrong value": (lambda rows: rows["awards"][0].update(points=99), {"wrong": 1, "different": ["awards"]}),
            "a wrong total": (lambda rows: rows["player_totals"][0].update(points=1), {"different": ["player_totals"]}),
            "a needless quarantine": (lambda rows: rows["quarantine"].append(rows["awards"][0]), {"different": ["quarantine"]}),
        }
        for name, (change, noticed) in changes.items():
            with self.subTest(change=name):
                rows = refresh(FEED)
                change(rows)
                verdict = judge(rows, refresh(FEED))
                self.assertEqual((verdict["different"], verdict["exactly_once"]), (noticed.get("different", []), not noticed))
                self.assertEqual({part: len(verdict[part]) for part in ("missing", "duplicated", "wrong")},
                                 {"missing": noticed.get("missing", 0), "duplicated": 0, "wrong": noticed.get("wrong", 0)})

    def test_only_listed_choices_are_accepted(self):
        for change in ({"save_cursor": "with-data"}, {"dedupe_key": None}, {"crash": 1}, {"project": "rewards-a"},
                       {"mode": "storm"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.lab.run({**REQUEST, **change})

    def test_output_of_another_program_has_no_verdict(self):
        with self.running(guest(complete(rows=[{"team": 1, "total": 2}]))):
            result = self.lab.run(REQUEST)["project"]
        self.assertIsNone(result["current"]["summary"])
        self.assertEqual(result["errors"], {})
        self.assertIsNone(self.lab.view()["projects"][0]["current"]["summary"])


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

    def test_both_exercises_answer_below_their_own_names(self):
        with self.running():
            status, result = self.call("POST", "/api/ingestion/run", REQUEST)
        self.assertEqual((status, result["project"]["current"]["summary"]["exactly_once"]), (200, True))
        for name, projects in {"ingestion": ["rewards-ingestion"], "workspace": ["rewards-a", "rewards-b"]}.items():
            status, view = self.call("GET", f"/api/{name}")
            self.assertEqual((status, [project["id"] for project in view["projects"]]), (200, projects))
            self.assertEqual(self.call("GET", f"/api/{name}/progress"), (200, {"active": None}))
            self.assertEqual(self.call("POST", f"/api/{name}/cancel", {}), (200, {"cancelled": False}))
        self.assertEqual(self.call("POST", "/api/ingestion/run", {**REQUEST, "crash": "yes"})[0], 400)

    def test_a_broken_exercise_does_not_look_like_a_recording(self):
        self.server.labs = {"ingestion": (None, "The local workspace could not be opened.")}
        self.assertEqual(self.call("GET", "/api/ingestion")[0], 503)
        self.assertEqual(self.call("GET", "/api/workspace")[0], 404)


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.evidence = json.loads((ROOT / "docs/evidence/ingestion.json").read_text())

    def test_recorded_evidence_is_complete_and_current(self):
        acceptance.validate_evidence(self.evidence)
        self.assertEqual(list(self.evidence["matrix"][0]["request"]), sorted(CHOICES))
        self.assertNotRegex(json.dumps(self.evidence), r"/Users/|/home/|/Volumes/|/private/|/var/|/tmp/")

    def chosen(self, evidence):
        return next(story for story in evidence["matrix"] if story["request"] == {
            "rate_limit": True, "repeated_page": True, "crash": True, "save_cursor": "after_data", "dedupe_key": "event_id"})

    def entry(self, evidence, event, **facts):
        return next(entry for entry in self.chosen(evidence)["datasets"]["timeline"]
                    if entry["event"] == event and facts.items() <= entry.items())

    def changed(self, change):
        """Change a copy and seal it again, so that the digest of the whole file cannot be what notices."""
        evidence = json.loads(json.dumps(self.evidence))
        change(evidence)
        return acceptance.sealed(evidence)

    def test_each_observation_matters_to_a_check(self):
        rows = lambda e: self.chosen(e)["datasets"]
        other = "sha256:" + "0" * 64
        changes = {
            "lost award": ("all_faults_together", lambda e: rows(e)["awards"].pop()),
            "award counted twice": ("every_choice", lambda e: rows(e)["awards"].append(rows(e)["awards"][0])),
            "changed points": ("all_faults_together", lambda e: rows(e)["awards"][0].update(points=9)),
            "refusal that no client received": ("rate_limit", lambda e: self.entry(e, "received", status=429).update(status=503)),
            "page lost after a kill": ("every_statement", lambda e: e["maps"][0].update(pages_fit=False)),
            "contradiction beside its award": ("every_statement", lambda e: e["withdrawals"][1]["points"][2]["left"].update(
                conflicts=["B"])),
            "impatient worker": ("rate_limit", lambda e: self.entry(e, "answer", status=200).update(at_ms=900)),
            "no refusal": ("rate_limit", lambda e: self.entry(e, "answer", status=429).update(status=503)),
            "page never kept": ("repeated_page", lambda e: rows(e)["raw_pages"].pop(1)),
            "changed page": ("kept_pages", lambda e: rows(e)["raw_pages"][0].update(
                body=rows(e)["raw_pages"][0]["body"].replace("10:00:02", "10:00:03"))),
            "worker that survived": ("crash_before", lambda e: self.entry(e, "ended", status=-9).update(status=0)),
            "cursor already moved": ("crash_before", lambda e: self.entry(e, "found").update(cursor="after-4")),
            "request for another page": ("every_choice", lambda e: self.entry(e, "answer", request=5).update(cursor="")),
            "skipped statement": ("every_statement", lambda e: e["maps"][1]["points"][0]["numbers"].pop()),
            "missing end of the map": ("every_statement", lambda e: e["maps"][0]["points"].pop()),
            "statement that nobody announced": ("every_statement", lambda e: e["maps"][0]["statements"].remove("COMMIT")),
            "lost after a kill": ("every_statement", lambda e: e["maps"][0]["points"][1]["end"]["awards"].pop()),
            "changed after a kill": ("every_statement", lambda e: e["maps"][0]["points"][1].update(digest=other)),
            "points that no event has": ("every_statement", lambda e: e["maps"][0]["points"][1]["left"].update(
                awards=[["A", 7, 9], ["B", 7, 8]], totals=[[7, 2, 17]])),
            "totals of another state": ("every_statement", lambda e: e["maps"][0]["points"][2]["left"]["totals"].pop()),
            "contradiction that stays": ("every_statement", lambda e: e["withdrawals"][1]["points"][0].update(digest=other)),
            "feed without a contradiction": ("every_statement", lambda e: e["withdrawals"][0]["attempt"].update(
                manifest=e["maps"][0]["attempt"]["manifest"])),
            "storm without kills": ("larger_feed", lambda e: e["storms"][2].update(kills=0)),
            "kills in one place": ("larger_feed", lambda e: e["storms"][2].update(places=1)),
            "early end of a wait": ("larger_feed", lambda e: e["storms"][0].update(early_requests=1)),
            "no pause after a failure": ("larger_feed", lambda e: e["storms"][0].update(pause_ms=30)),
            "trouble that never came": ("larger_feed", lambda e: e["storms"][0]["trouble"].pop("older page")),
            "wrong result of a storm": ("larger_feed", lambda e: e["storms"][3].update(digest=other)),
            "nothing new": ("next_sync", lambda e: [entry for entry in e["later"][0]["datasets"]["timeline"]
                                                    if entry["event"] == "answer"][-1].update(deliveries=[])),
            "wrong total at the end": ("next_sync", lambda e: e["later"][0]["verdict"].update(different=["player_totals"])),
            "wrong place at the end": ("next_sync", lambda e: e["later"][0]["datasets"]["saved_cursor"][0].update(
                cursor="after-3")),
            "another error": ("failed_sync", lambda e: e["outage"][0]["errors"].pop()),
            "published failure": ("failed_sync", lambda e: e["outage"][0]["current"].update(after="run-other")),
        }
        self.assertEqual({name.split("_")[0] for name, _ in changes.values()},
                         {check.__name__.split("_")[0] for check in acceptance.CHECKS})
        for name, (check, change) in changes.items():
            with self.subTest(change=name):
                failed = [name for name, problems in acceptance.assess(self.changed(change)).items() if problems]
                self.assertTrue(any(name.startswith(check) for name in failed), failed)

    def test_pauses_last_twenty_milliseconds_on_average(self):
        for missing in (0, 1):
            with self.subTest(missing=missing):
                evidence = self.changed(lambda e: e["storms"][0].update(
                    pause_ms=20 * e["storms"][0]["pauses"] - missing))
                problems = [*acceptance.larger_feed_survives_random_kills(evidence)]
                self.assertEqual(len(problems), missing, problems)

    def test_a_replay_that_stops_is_a_result_as_well(self):
        body = json.dumps({"deliveries": [{**FEED[0], "points": 2**40}]})
        self.assertIn("DuckDB stopped: Conversion Error", acceptance.replayed((body,), "event_id"))

    def test_records_that_do_not_fit_together_block_the_build(self):
        # Trust the recorded code here, so that each change below must be found on its own.
        manifest = self.evidence["matrix"][0]["attempt"]["manifest"]
        self.enterContext(patch.object(runs, "RUNNER_DIGEST", manifest["code"]["runner_digest"]))
        self.enterContext(patch.object(acceptance, "HOST_DIGEST", self.evidence["host"]["code"]))
        self.enterContext(patch.object(acceptance, "source_digests", lambda files: (
            manifest["input"]["files"], manifest["code"]["digest"])))
        acceptance.validate_evidence(self.evidence)
        record = lambda e: self.chosen(e)["attempt"]["manifest"]
        other = "sha256:" + "0" * 64

        def swap(evidence):
            first, second = evidence["matrix"][0], evidence["matrix"][5]
            first["attempt"], second["attempt"] = second["attempt"], first["attempt"]

        changes = {
            "missing choice": lambda e: e["matrix"].pop(), "missing storm": lambda e: e["storms"].pop(),
            "another request": lambda e: e["slower"][0]["request"].update(retry_after=1),
            "older checks": lambda e: e["host"].update(code=other),
            "another runner": lambda e: record(e)["code"].update(runner_digest=other),
            "another program": lambda e: e["storms"][0]["attempt"]["manifest"]["code"].update(digest=other),
            "leftover container": lambda e: e["maps"][0]["attempt"]["cleanup"].update(container_removed=False),
            "swapped runs": swap,
            "one run for two requests": lambda e: record(e).update(
                run_id=e["matrix"][1]["attempt"]["manifest"]["run_id"]),
            "another seed": lambda e: record(e).update(seed=7),
            "successful outage": lambda e: e["outage"][0].update(attempt=e["later"][0]["attempt"]),
            "another output": lambda e: record(e)["output"].update(digest=other),
            "changed story of the worker": lambda e: self.entry(e, "saved").update(added=["C"]),
            "changed verdict": lambda e: self.chosen(e)["verdict"].update(missing=["A"]),
        }
        for name, change in changes.items():
            with self.subTest(change=name), self.assertRaises(ValueError):
                acceptance.validate_evidence(self.changed(change))
        self.evidence["storms"][0]["kills"] = 9999
        with self.assertRaisesRegex(ValueError, "edited"):
            acceptance.validate_evidence(self.evidence)

    def test_unusable_engine_is_named_by_the_check(self):
        docker = FakeDocker(self, create_error="No such image")
        result = subprocess.run([sys.executable, "-m", "ingestion.acceptance"], cwd=ROOT, timeout=60,
                                env=docker.environment, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("No such image", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_failed_checks_are_named_and_write_no_evidence(self):
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / "evidence.json"
        self.evidence["later"][0]["verdict"]["different"] = ["awards"]
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(acceptance, "record", return_value=self.evidence),
              patch.object(sys, "argv", ["acceptance", "--output", str(target)]),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop):
            acceptance.main()
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("FAIL  next_sync_reads_only_what_is_new", out.getvalue())
        self.assertIn("The second sync left other rows than the full pass in awards.", err.getvalue())
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
