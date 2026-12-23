"""Check the rewards exercise, its loopback API, recorded evidence and the isolation probe."""

import contextlib
import fcntl
import functools
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from lakehouse.runner.server import SLOT, NotebookHandler, open_lab
from tests.workspace_support import (
    ROOT, RUNTIME, FakeDocker, StoreCase, complete, guest, output, removed, wait_for,
)
from workspace_runner import acceptance, container, runs, store
from workspace_runner.lab import EXPECTED, FIXTURE, HISTORY, Lab, fixture_files, parameters_file, summarize
from workspace_runner.manifest import files_digest, new_run_id, rows_digest
from workspace_runner.store import Busy, Workspace

REQUEST = {"project": "rewards-a", "seed": 42, "dedupe_key": "none", "partitions": 1,
           "row_delay_ms": 0, "cancel_after_rows": 0}


class RewardsFixtureTest(unittest.TestCase):
    def compact(self, policy, changes=()):
        module = types.ModuleType("workspace_io")
        module.parameters, module.seed, module.read_rows, module.write_rows = {}, 0, None, None
        with patch.dict(sys.modules, {"workspace_io": module}):
            scope = {"__name__": "fixture"}
            exec(compile((FIXTURE / "main.py").read_text(), "main.py", "exec"), scope)
        lines = (FIXTURE / "input/deliveries.jsonl").read_text().splitlines()
        deliveries = [*map(json.loads, lines), *changes]
        results = [scope["compact"](order, policy) for order in (deliveries, deliveries[::-1])]
        self.assertEqual(*[rows_digest({"awards": a, "quarantine": q}) for a, q in results])
        return results[0]

    def test_duplicate_policies_expose_both_errors(self):
        for policy, points in (("event_id", 25), ("none", 33), ("player_points", 17)):
            with self.subTest(policy=policy):
                awards, quarantine = self.compact(policy)
                self.assertEqual(summarize({"awards": awards})["points"], points)
                self.assertEqual(quarantine, [])
        self.assertEqual(summarize({"awards": self.compact("event_id")[0]}), EXPECTED)

    def test_conflicting_payloads_are_quarantined(self):
        event = json.loads((FIXTURE / "input/deliveries.jsonl").read_text().splitlines()[-1])
        awards, quarantine = self.compact("event_id", [{**event, "points": 90, "ingested_at": "2026-01-05T10:09:00Z"}])
        self.assertEqual({row["event_id"] for row in awards}, {"A", "B"})
        self.assertEqual(sorted(row["points"] for row in quarantine), [9, 90])


class LabCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.lab = Lab(self.root)
        self.project = self.lab.workspace.project("rewards-a")

    @contextlib.contextmanager
    def scripted(self, runner=None):
        real = runs.execute
        with patch("workspace_runner.runs.execute",
                   lambda project, **options: real(project, runner=runner or guest(), **options)):
            yield


class LabTest(LabCase):
    def test_run_interrupt_and_restore(self):
        with self.scripted():
            first = self.lab.run(REQUEST)["project"]
            stopped = self.lab.run({**REQUEST, "dedupe_key": "event_id", "cancel_after_rows": 1})["project"]
        self.assertEqual(first["last"]["attempt"]["manifest"]["status"], "succeeded")
        self.assertEqual(stopped["last"]["attempt"]["manifest"]["status"], "cancelled")
        self.assertEqual(stopped["last"]["progress"]["staged_rows"], 1)
        run_id = first["last"]["attempt"]["manifest"]["run_id"]
        self.assertEqual(stopped["current"]["manifest"]["run_id"], run_id)
        self.assertEqual(stopped["parameters"]["dedupe_key"], "event_id")
        restored = self.lab.restore({"project": "rewards-a", "run_id": run_id})
        self.assertEqual(restored["project"]["parameters"]["dedupe_key"], "none")
        self.assertIsNone(self.lab.view()["projects"][1]["current"])

    def test_rejects_unlisted_input(self):
        for change in ({"project": "../x"}, {"project": []}, {"partitions": True}, {"partitions": 3}, {"seed": "42"},
                       {"dedupe_key": "sql"}, {"cancel_after_rows": 9}, {"extra": 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.lab.run({**REQUEST, **change})
        with self.assertRaises(ValueError):
            self.lab.restore({"project": "rewards-a", "run_id": "../../rewards-b"})
        self.assertEqual(self.lab.cancel(), {"cancelled": False})
        self.assertEqual(self.lab.progress(), {"active": None})

    def test_values_edited_by_hand_are_offered_but_not_replaced(self):
        body = b'{"row_delay_ms": 250, "seed": 5,  "dedupe_key": "none", "partitions": 1}'
        self.project.write("parameters.json", body)
        with self.scripted():
            result = self.lab.run({**REQUEST, "row_delay_ms": 250, "seed": 5})
            manifest = result["project"]["last"]["attempt"]["manifest"]
            self.assertEqual((manifest["seed"], manifest["parameters"]["row_delay_ms"]), (5, 250))
            self.assertEqual(self.project.read("parameters.json"), body)
            for change in ({"row_delay_ms": 300}, {"row_delay_ms": None}, {"seed": "5"}):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Choose a listed value"):
                    self.lab.run({**REQUEST, "row_delay_ms": 250, "seed": 5, **change})
            self.assertEqual(self.lab.run(REQUEST)["project"]["parameters"]["row_delay_ms"], 0)

    def test_custom_programs_and_parameters_survive(self):
        self.project.write("parameters.json", parameters_file(42, window_minutes=5))
        with self.scripted(guest(complete(rows=[{"team": 1, "total": 2}]))):
            result = self.lab.run(REQUEST)["project"]
        self.assertEqual(result["parameters"]["window_minutes"], 5)
        self.assertIsNone(result["current"]["summary"])
        self.assertEqual(result["errors"], {})
        self.assertIsNone(summarize({"awards": [{"player": 1, "points": "8"}]}))
        self.assertIsNone(summarize({"sessions": [{"session": 1}]}))
        self.assertEqual(summarize({"quarantine": [{"event_id": "C"}]}), {"awards": 0, "players": 0, "points": 0})

    def test_one_damaged_project_does_not_hide_the_rest(self):
        with self.scripted():
            self.lab.run(REQUEST)
            self.lab.run({**REQUEST, "seed": 7})
            path = self.project.path / "snapshots" / self.project.current()
            (path / "output/awards/part-00000.jsonl").write_bytes(b"{}\n")
            damaged, other = self.lab.view()["projects"]
            self.assertEqual(list(damaged["errors"]), ["snapshot"])
            self.assertIn("failed verification", damaged["errors"]["snapshot"])
            self.assertIsNone(damaged["current"])
            self.assertEqual((len(damaged["runs"]), damaged["seed"], other["errors"]), (2, 7, {}))
            self.assertEqual(self.lab.run(REQUEST)["project"]["errors"], {})
            (self.project.path / "runs" / f"{new_run_id()}.json").write_text("{}")
            restarted = Lab(self.root)
            self.assertEqual(list(restarted.view()["projects"][0]["errors"]), ["history"])
            restarted.recover()
            self.assertEqual(restarted.view()["projects"][0]["errors"], {})
        self.lab.workspace.project("rewards-b").write("parameters.json", b"[")
        broken = self.lab.view()["projects"][1]
        self.assertEqual(broken["errors"], {"files": "parameters.json is not valid JSON."})
        self.assertIsNone(broken["parameters"])

    def test_history_always_contains_the_current_snapshot(self):
        with self.scripted():
            self.lab.run(REQUEST)
            for _ in range(HISTORY):
                shown = self.lab.run({**REQUEST, "cancel_after_rows": 1})["project"]
        statuses = [entry["manifest"]["status"] for entry in shown["runs"]]
        self.assertEqual(statuses, ["cancelled"] * HISTORY + ["succeeded"])
        self.assertEqual(shown["runs"][-1]["manifest"], shown["current"]["manifest"])
        self.assertIn(f"latest {HISTORY} attempts", (ROOT / "site/workspace.html").read_text())

    def test_last_run_belongs_to_the_newest_attempt(self):
        with self.scripted(guest(outcome=container.Outcome("exited", 0, log="a note\n"))):
            self.lab.run(REQUEST)
        last = self.lab.view()["projects"][0]["last"]
        self.assertEqual((last["attempt"]["log"], last["progress"]["staged_rows"]), ("a note\n", 2))
        self.assertIsNone(Lab(self.root).view()["projects"][0]["last"])
        runs.execute(self.project, runner=guest())
        self.assertIsNone(self.lab.view()["projects"][0]["last"])
        with self.scripted():
            self.lab.run(REQUEST)
        shutil.rmtree(self.project.path)
        self.assertIsNone(self.lab.view()["projects"][0]["last"])

    def test_opening_never_waits_for_docker(self):
        StoreCase.crash_before_commit(self, project="rewards-a", root=self.root)
        with patch("workspace_runner.container.remove", side_effect=AssertionError):
            lab = Lab(self.root)
            self.assertEqual(lab.view()["projects"][0]["runs"][0]["manifest"]["status"], "running")
        lab.recover()
        self.assertEqual(lab.view()["projects"][0]["runs"][0]["manifest"]["status"], "interrupted")

    crash = StoreCase.crash

    def test_run_follows_a_restore_that_stopped_halfway(self):
        with self.scripted():
            run_id = self.lab.run(REQUEST)["project"]["current"]["manifest"]["run_id"]
            self.crash(f"""
                from pathlib import Path
                rename = Path.rename
                def limited(self, target):
                    if self.name == "source.next":
                        os._exit(9)
                    return rename(self, target)
                with patch.object(Path, "rename", limited):
                    project.restore({run_id!r})
            """, project="rewards-a", root=self.root)
            self.assertIn("missing", self.lab.view()["projects"][0]["errors"]["files"])
            self.assertEqual(self.lab.run(REQUEST)["project"]["last"]["attempt"]["manifest"]["status"], "succeeded")

    def test_opens_beside_other_processes_and_folders(self):
        with self.project.lock():
            lab = Lab(self.root)
            lab.recover()
            self.assertEqual(len(lab.view()["projects"]), 2)
        (self.root / "projects/backup").mkdir()
        (self.root / "projects/notes").touch()
        (self.root / "projects/mine").symlink_to(self.project.path)
        self.assertEqual(len(Lab(self.root).view()["projects"]), 2)
        for path in self.project.path.iterdir():
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        for lab in (self.lab, Lab(self.root)):
            self.assertEqual([project["errors"] for project in lab.view()["projects"]], [{}, {}])

    def test_deleted_snapshots_are_named_and_replaced(self):
        with self.scripted():
            run_id = self.lab.run(REQUEST)["project"]["current"]["manifest"]["run_id"]
            shutil.rmtree(self.project.path / "snapshots")
            shown = self.lab.view()["projects"][0]
            self.assertEqual((shown["current"], shown["errors"]),
                             (None, {"snapshot": f"Snapshot {run_id} does not exist."}))
            self.assertEqual(self.lab.run(REQUEST)["project"]["errors"], {})

    def test_two_servers_can_open_a_new_workspace_together(self):
        root, barrier = self.root / "shared", threading.Barrier(4)

        def opened(_):
            barrier.wait()
            return len(Lab(root).view()["projects"])

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(opened, range(4))), [2] * 4)

    def test_closing_cancels_the_active_run(self):
        writing, results = threading.Event(), []

        def slow(store_id, run_id, payload, limits, cancel, on_line):
            on_line(RUNTIME)
            writing.set()
            wait_for(cancel.is_set)
            return container.Outcome("cancelled")

        with self.scripted(slow):
            worker = threading.Thread(target=lambda: results.append(self.lab.run(REQUEST)))
            worker.start()
            self.assertTrue(writing.wait(10))
            self.lab.close()
            self.assertIsNone(self.lab.active)
            worker.join(10)
        self.assertEqual(results[0]["project"]["last"]["attempt"]["manifest"]["status"], "cancelled")

    def test_closing_waits_for_a_slow_engine_and_refuses_new_runs(self):
        creating, answered = threading.Event(), threading.Event()

        def slow(store_id, run_id, payload, limits, cancel, on_line):
            creating.set()
            answered.wait(20)
            return container.Outcome("cancelled")

        # An hour passes between two looks at the clock, so any deadline would end the wait at once.
        clock = types.SimpleNamespace(sleep=time.sleep, monotonic=itertools.count(0, 3600).__next__)
        with self.scripted(slow), patch("workspace_runner.lab.time", clock):
            worker = threading.Thread(target=self.lab.run, args=(REQUEST,))
            worker.start()
            self.assertTrue(creating.wait(10))
            closer = threading.Thread(target=self.lab.close)
            closer.start()
            closer.join(0.3)
            waited = closer.is_alive()
            answered.set()
            closer.join(10)
            worker.join(10)
            with self.assertRaisesRegex(Busy, "stopping"):
                self.lab.run(REQUEST)
        self.assertTrue(waited)
        self.assertEqual([entry["manifest"]["status"] for entry in self.project.runs()], ["cancelled"])

    def test_closing_leaves_a_run_that_only_waits_for_a_file(self):
        """Another process can keep the working files locked before a run begins and after it has settled."""
        for moment in ("before", "after"):
            lab, started = Lab(self.root), []
            with (self.subTest(moment=moment), patch("workspace_runner.lab.SPARE_SECONDS", 0.3),
                  (self.project.path / ".source.lock").open("w") as holder):
                def engine(store_id, run_id, payload, limits, cancel, on_line):
                    started.append(run_id)
                    fcntl.flock(holder, fcntl.LOCK_EX)
                    wait_for(cancel.is_set)
                    return container.Outcome("cancelled")

                if moment == "before":
                    fcntl.flock(holder, fcntl.LOCK_EX)
                with self.scripted(engine):
                    worker = threading.Thread(target=lab.run, args=(REQUEST,))
                    worker.start()
                    wait_for(lambda: lab.active and (moment == "before" or started))
                    closer = threading.Thread(target=lab.close, daemon=True)
                    closer.start()
                    closer.join(10)
                    closed = not closer.is_alive()
                    fcntl.flock(holder, fcntl.LOCK_UN)
                    worker.join(10)
                self.assertTrue(closed)
                self.assertEqual(len(started), moment == "after", "A run that was cancelled early needs no container.")
                self.assertEqual(self.project.runs()[0]["manifest"]["status"], "cancelled")


class RecoveryTest(StoreCase):
    def test_recovery_waits_for_files_that_stay_locked(self):
        """The server recovers once. If it gave up, a container could stay and nothing would say so."""
        lab = Lab(self.root)
        project = lab.workspace.project("rewards-a")
        self.crash_before_commit(project="rewards-a")
        self.assertEqual(project.runs()[0]["manifest"]["status"], "running")
        # An hour passes between two looks at the clock, so any deadline would end the wait at once.
        clock = types.SimpleNamespace(sleep=time.sleep, monotonic=itertools.count(0, 3600).__next__)
        with ((project.path / ".source.lock").open("w") as holder,
              patch("workspace_runner.store.time", clock, create=True)):
            fcntl.flock(holder, fcntl.LOCK_EX)
            worker = threading.Thread(target=lab.recover)
            worker.start()
            worker.join(0.3)
            waited = worker.is_alive()
            fcntl.flock(holder, fcntl.LOCK_UN)
            worker.join(10)
        self.assertTrue(waited)
        self.assertEqual(project.runs()[0]["manifest"]["status"], "interrupted")


class QuietNotebook(NotebookHandler):
    def log_message(self, format_string, *args):
        pass


class ApiTest(LabCase):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(QuietNotebook, directory=str(self.root)))
        self.addCleanup(self.server.server_close)
        self.server.labs = {"workspace": (self.lab, None)}
        worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, payload=None, origin=None, host=None):
        local = f"127.0.0.1:{self.server.server_port}"
        connection = HTTPConnection(local, timeout=20)
        try:
            connection.request(method, path, None if payload is None else json.dumps(payload), {
                "Content-Type": "application/json", "Origin": origin or f"http://{local}", "Host": host or local})
            response = connection.getresponse()
            body = response.read()
            is_json = response.headers.get_content_type() == "application/json"
            return response.status, json.loads(body) if is_json else None
        finally:
            connection.close()

    def test_routes(self):
        with self.scripted():
            status, result = self.call("POST", "/api/workspace/run", REQUEST)
        manifest = result["project"]["last"]["attempt"]["manifest"]
        self.assertEqual((status, manifest["status"]), (200, "succeeded"))
        status, view = self.call("GET", "/api/workspace")
        self.assertEqual((status, len(view["projects"][0]["runs"])), (200, 1))
        self.assertEqual(self.call("GET", "/api/workspace/progress"), (200, {"active": None}))
        for run_id, expected in ((manifest["run_id"], 200), ("", 400), (None, 400)):
            answer = self.call("POST", "/api/workspace/restore", {"project": "rewards-a", "run_id": run_id})
            self.assertEqual(answer[0], expected)
        self.assertEqual(self.call("POST", "/api/workspace/run", {**REQUEST, "project": "x"})[0], 400)
        self.assertEqual(self.call("POST", "/api/workspace/run", ["run"])[0], 400)
        self.assertEqual(self.call("POST", "/api/workspace/run", REQUEST, origin="http://localhost")[0], 403)
        self.assertEqual(self.call("GET", "/api/workspace", host="attacker.example")[0], 403)
        with self.project.lock():
            self.assertEqual(self.call("POST", "/api/workspace/run", REQUEST)[0], 409)

    def test_slot_is_free_before_the_answer_arrives(self):
        held, respond = [], NotebookHandler.respond

        def watched(handler, *arguments):
            held.append(SLOT.locked())
            respond(handler, *arguments)

        with patch.object(NotebookHandler, "respond", watched), self.scripted():
            statuses = [self.call("POST", "/api/workspace/run", {**REQUEST, "project": project})[0]
                        for project in ("rewards-a", "unknown")]
        self.assertEqual((statuses, held), ([200, 400], [False, False]))

    def test_missing_workspace_leaves_the_notebook_available(self):
        blocked = self.root / "file"
        blocked.write_text("not a directory")
        with contextlib.redirect_stdout(open(os.devnull, "w")) as sink:
            self.addCleanup(sink.close)
            lab, problem = open_lab(blocked)
            with patch.dict(sys.modules, {"workspace_runner.lab": None}):
                self.assertEqual(open_lab(self.root), (None, problem))
        self.assertIsNone(lab)
        self.assertNotIn(str(self.root), problem)
        self.server.labs = {"workspace": (lab, problem)}
        self.assertEqual(self.call("GET", "/api/workspace"), (503, {"error": problem}))
        self.assertEqual(self.call("POST", "/api/workspace/run", REQUEST)[0], 503)
        self.server.labs = {}
        self.assertEqual(self.call("GET", "/api/workspace")[0], 404)
        self.assertEqual(open_lab(self.root)[1], None)

    def test_cancel_reaches_a_run_that_holds_the_slot(self):
        writing, results = threading.Event(), []

        def slow(store_id, run_id, payload, limits, cancel, on_line):
            for line in [RUNTIME, *output()[:2]]:
                on_line(line)
            writing.set()
            wait_for(cancel.is_set)
            return container.Outcome("cancelled")

        with self.scripted(slow):
            worker = threading.Thread(target=lambda: results.append(self.call("POST", "/api/workspace/run", REQUEST)))
            worker.start()
            self.assertTrue(writing.wait(10))
            active = self.call("GET", "/api/workspace/progress")[1]["active"]
            self.assertEqual((active["project"], active["progress"]["staged_rows"]), ("rewards-a", 1))
            self.assertEqual(self.call("GET", "/api/workspace")[1]["active"], active)
            status, refusal = self.call("POST", "/api/workspace/run", REQUEST)
            self.assertEqual(status, 409)
            self.assertIn("workspace run", refusal["error"])
            self.assertEqual(self.call("POST", "/api/workspace/cancel", {}), (200, {"cancelled": True}))
            worker.join(10)
        self.assertEqual(results[0][1]["project"]["last"]["attempt"]["manifest"]["status"], "cancelled")


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.evidence = json.loads((ROOT / "docs/evidence/workspace.json").read_text())

    def test_recorded_evidence_is_complete_and_current(self):
        acceptance.validate_evidence(self.evidence)
        self.assertNotRegex(json.dumps(self.evidence), r"/Users/|/home/|/Volumes/|/private/|/var/|canary-[0-9a-f]")

    def test_inconsistent_evidence_blocks_the_build(self):
        # Trust the recorded runner here, so that each change below must be found on its own.
        recorded = self.evidence["matrix"][0]["attempt"]["manifest"]["code"]["runner_digest"]
        self.enterContext(patch.object(runs, "RUNNER_DIGEST", recorded))
        acceptance.validate_evidence(self.evidence)

        def other_runner(evidence):
            for record in evidence["matrix"]:
                record["attempt"]["manifest"]["code"]["runner_digest"] = "sha256:" + "0" * 64

        def other_program(evidence):
            evidence["matrix"][3]["attempt"]["manifest"]["code"]["digest"] = "sha256:" + "0" * 64

        def other_image(evidence):
            evidence["matrix"][5]["attempt"]["manifest"]["dependencies"]["image"] = "python@sha256:" + "0" * 64

        def other_input(evidence):
            source = evidence["matrix"][7]["attempt"]["manifest"]["input"]
            source["files"] = {"input/deliveries.jsonl": "sha256:" + "0" * 64}
            source["digest"] = files_digest(source["files"])

        changes = {
            "failed check": lambda e: e["checks"].update(project_isolation=False),
            "missing check": lambda e: e["checks"].pop("project_isolation"),
            "missing choice": lambda e: e["matrix"].pop(),
            "missing cleanup": lambda e: e["matrix"][0]["attempt"]["cleanup"].clear(),
            "partial cleanup": lambda e: e["matrix"][0]["attempt"]["cleanup"].pop("staging_removed"),
            "wrong total": lambda e: e["matrix"][0]["current"]["summary"].update(points=33),
            "wrong digest": lambda e: e["matrix"][0]["current"]["manifest"]["output"].update(
                digest="sha256:" + "0" * 64),
            "other runner": other_runner, "other program": other_program, "other image": other_image,
            "other input": other_input,
        }
        for name, change in changes.items():
            evidence = json.loads(json.dumps(self.evidence))
            change(evidence)
            with self.subTest(change=name), self.assertRaises(ValueError) as caught:
                acceptance.validate_evidence(evidence)
            if name.startswith("other"):
                self.assertIn("Record it again", str(caught.exception))

    def test_unusable_engine_is_named_by_the_check(self):
        docker = FakeDocker(self, create_error="No such image")
        result = subprocess.run([sys.executable, "-m", "workspace_runner.acceptance"], cwd=ROOT, timeout=60,
                                env=docker.environment, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn(runs.ENGINE_FAILED, result.stderr)
        self.assertIn("No such image", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


    def test_evidence_can_go_to_a_new_folder(self):
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / "new" / "folder" / "workspace.json"
        choices = lambda root, seed: [r for r in self.evidence["matrix"] if r["request"]["seed"] == seed]
        with (patch.object(acceptance, "verify", return_value=(self.evidence["checks"], self.evidence["facts"])),
              patch.object(acceptance, "record_choices", choices),
              patch.object(acceptance, "validate_evidence", lambda evidence: evidence),
              patch.object(sys, "argv", ["acceptance", "--output", str(target)]),
              contextlib.redirect_stdout(io.StringIO())):
            acceptance.main()
        self.assertEqual(json.loads(target.read_text())["matrix"], self.evidence["matrix"])

    def test_early_end_of_the_interrupted_run_is_explained(self):
        root, real = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve(), runs.execute
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.enterContext(patch("workspace_runner.container.containers", lambda store_id: {}))
        failed = {"manifest": {"status": "failed"}, "reason": "The program exited with status 3.", "log": ""}
        for ending, error in ((TypeError("status 3"), TypeError), (failed, RuntimeError)):
            def execute(project, **options):
                if "observer" not in options:
                    return real(project, runner=guest(), **options)
                if ending is failed:
                    return failed
                raise ending

            with (self.subTest(error=error.__name__), patch("workspace_runner.runs.execute", execute),
                  self.assertRaisesRegex(error, "status 3")):
                acceptance.verify(root / error.__name__)


@unittest.skipUnless(os.environ.get("STUDIO_TEST_DOCKER") == "1", "Enable local Docker tests explicitly")
class AcceptanceFaultTest(unittest.TestCase):
    """Break the cleanup and the recovery with real containers. A check that still passes would prove nothing."""

    def test_hidden_faults_fail_their_own_checks(self):
        record, kill, successes, leftovers = store.Project.record, acceptance.killed_run, Counter(), {}
        # Each workspace has the name of its fault. A number is the successful run that leaves a file behind:
        # the first one of project A, or the isolation probe beside the running project B.
        expected = {"1": {"cleanup_after_success", "recovery_after_host_kill"},
                    "6": {"cleanup_after_success", "recovery_after_host_kill"},
                    "stopped": {"recovery_after_host_kill"}}

        def faulty_record(project, manifest, **facts):
            fault = project.workspace.root.name
            if manifest["status"] == "interrupted" and fault != "stopped":
                return  # Recovery reports a state that it never stored.
            record(project, manifest, **facts)
            if manifest["status"] == "succeeded":
                successes[fault] += 1
                if str(successes[fault]) == fault:
                    leftovers[fault] = project.path / "staging" / "left-behind"
                    leftovers[fault].write_text("synthetic leftover")

        def faulty_kill(project):
            run_id = kill(project)
            if project.workspace.root.name == "stopped":
                # The orphan has ended by itself, so nothing shows that recovery can stop a running one.
                containers = container.containers(project.workspace.id)
                subprocess.run(["docker", "kill", *containers], check=True, capture_output=True, timeout=30)
            return run_id

        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        with (patch.object(store.Project, "record", faulty_record), patch.object(acceptance, "killed_run", faulty_kill),
              ThreadPoolExecutor(3) as pool):
            results = [checks for checks, _ in pool.map(acceptance.verify, (root / fault for fault in expected))]
        for (fault, names), checks in zip(expected.items(), results):
            with self.subTest(fault=fault):
                self.assertEqual({name for name, passed in checks.items() if not passed}, names)
        for path in leftovers.values():
            self.assertFalse(path.exists(), "A later run removes the file, so only an early look can find it.")
        self.assertEqual(set(leftovers), {"1", "6"})


@unittest.skipUnless(os.environ.get("STUDIO_TEST_DOCKER") == "1", "Enable local Docker tests explicitly")
class IsolationProbeTest(unittest.TestCase):
    """Weaken one restriction at a time. A check that still passes would prove nothing."""

    def test_probe_accepts_the_real_flags_and_detects_each_weakness(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        neighbor = root / "neighbor"
        neighbor.mkdir(mode=0o755)
        marker = "canary-" + "b" * 32
        (neighbor / "canary.txt").write_text(marker)
        (neighbor / "canary.txt").chmod(0o644)
        flags = container.ISOLATION
        without = lambda *names: tuple(flag for flag in flags if flag not in names)
        variants = {
            "restricted": flags,
            "shared processes": (*flags, "--pid=host"),
            "host mount": (*flags, "--volume", f"{neighbor}:/neighbor:ro"),
            "same host path": (*flags, "--volume", f"{neighbor}:{neighbor}:ro"),
            "network": without("--network=none"),
            "writable root": without("--read-only"),
            "capabilities": without("--cap-drop=ALL"),
            "new privileges": without("--security-opt", "no-new-privileges=true"),
            "root user": tuple("0:0" if flag == "65534:65534" else flag for flag in flags),
            "shared memory": tuple("--ipc=host" if flag == "--ipc=none" else flag for flag in flags),
        }

        def attempt(name, chosen):
            project = Workspace(root / name.replace(" ", "-")).create(
                "rewards-a", {**fixture_files(), "input/canary.txt": b"canary-" + b"a" * 32})
            real = container.run
            result = runs.execute(acceptance.prepare_probe(project, neighbor / "canary.txt"),
                                  runner=functools.partial(real, isolation=chosen))
            self.assertEqual(result["manifest"]["status"], "succeeded", result)
            seen, limits = project.snapshot()[2]["probe"][0], result["manifest"]["limits"]
            self.assertTrue(acceptance.limited(seen, limits), seen["limits"])
            for name in ("memory_mb", "cpu_percent", "pids"):
                self.assertFalse(acceptance.limited(seen, {**limits, name: limits[name] + 1}), name)
            return acceptance.isolated(seen, "canary-" + "a" * 32, marker)

        with ThreadPoolExecutor(3) as pool:
            results = dict(zip(variants, pool.map(attempt, variants, variants.values())))
        self.assertEqual(results, {name: name == "restricted" for name in variants})


if __name__ == "__main__":
    unittest.main()
