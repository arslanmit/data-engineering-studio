"""Check the release exercise, the rules of its program and the evidence that the acceptance check records."""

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

from lakehouse.runner.server import LABS, NotebookHandler, open_lab
from release import acceptance
from release.lab import CHOICES, ReleaseLab, project_files
from release.project import release as program
from release.reconcile import CHANGED, INCOMPLETE, MIXTURE, NOTHING, OTHER, TABLES, WINDOW_1, WINDOW_2, describe
from scripts.build_site import release_page
from tests.release_support import LocalCase, local, slow, whole_evidence
from tests.workspace_support import ROOT, FakeDocker, complete, guest
from warehouse.lab import read_lines
from workspace_runner import runs

REQUEST = {"project": "rewards-release", "cancel_after_rows": 0, "missing_loads": True, "changed_artifact": True,
           "crash": True, **acceptance.SAFE}
EVIDENCE = ROOT / "docs/evidence/release.json"


def built(step):
    rows = [row for row in read_lines(project_files()[acceptance.TABLE_ROWS]) if row["step"] == step]
    return {name: [row["row"] for row in rows if row["table"] == name] for name in TABLES}


class LabCase(LocalCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.lab = ReleaseLab(self.root)

    @contextlib.contextmanager
    def running(self, runner=local):
        real = runs.execute
        with patch("workspace_runner.runs.execute", lambda project, **options: real(project, runner=runner, **options)):
            yield


@slow
class LabTest(LabCase):
    def test_a_choice_runs_and_is_judged_by_what_readers_saw(self):
        with self.running():
            safe = self.lab.run(REQUEST)["project"]
            unsafe = self.lab.run({**REQUEST, "window_check": "last_load", "switch": "copy",
                                   "restore": "repeat_build"})["project"]
        summary = safe["current"]["summary"]
        self.assertEqual((summary["wrong_steps"], summary["restored"], safe["errors"]), ([], True, {}))
        self.assertEqual(set(summary["files"]), set(project_files()))
        self.assertEqual({step["view"] for step in summary["steps"]}, {NOTHING, WINDOW_1, WINDOW_2})
        summary = unsafe["current"]["summary"]
        self.assertFalse(summary["restored"])
        self.assertLessEqual({INCOMPLETE, MIXTURE}, {step["view"] for step in summary["steps"]})

    def test_only_listed_choices_are_accepted(self):
        for change in ({"switch": "link"}, {"restore": None}, {"crash": 1}, {"project": "rewards-a"},
                       {"mode": "crash_map"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.lab.run({**REQUEST, **change})

    def test_output_of_another_program_has_no_verdict(self):
        with self.running(guest(complete(rows=[{"team": 1, "total": 2}]))):
            result = self.lab.run(REQUEST)["project"]
        self.assertIsNone(result["current"]["summary"])
        self.assertEqual(result["errors"], {})


@slow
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
        connection = HTTPConnection(host, timeout=600)  # A run needs its time on a busy computer.
        try:
            connection.request(method, path, None if payload is None else json.dumps(payload),
                               {"Content-Type": "application/json", "Origin": f"http://{host}"})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_the_exercise_answers_below_its_own_name(self):
        with self.running():
            status, result = self.call("POST", "/api/release/run", REQUEST)
        summary = result["project"]["current"]["summary"]
        self.assertEqual((status, summary["wrong_steps"], summary["restored"]), (200, [], True))
        status, view = self.call("GET", "/api/release")
        self.assertEqual((status, [project["id"] for project in view["projects"]]), (200, ["rewards-release"]))
        self.assertEqual(self.call("GET", "/api/release/progress"), (200, {"active": None}))
        self.assertEqual(self.call("POST", "/api/release/cancel", {}), (200, {"cancelled": False}))
        self.assertEqual(self.call("POST", "/api/release/run", {**REQUEST, "crash": "yes"})[0], 400)
        for name in ("ingestion", "warehouse", "workspace"):  # The other exercises still answer.
            self.assertEqual(self.call("GET", f"/api/{name}")[0], 200)


class RefusalTest(unittest.TestCase):
    def test_only_named_loads_count(self):
        for reason, loads in (
            ("Window 2 is incomplete. Missing loads: 5, 6, 7. Changed loads: none.", {5, 6, 7}),
            ("Window 2 is incomplete: 3 of 4 loads are missing. Missing loads: 5, 6, 7.", {5, 6, 7}),
            ("Window 2 (loads 5 to 8) is incomplete. Missing loads: 5, 6 and 7.", {5, 6, 7}),
            ("3 loads never came: 5-7.", {5, 6, 7}), ("5, 6 and 7 loads are missing.", {5, 6, 7}),
            ("Missing loads: 5, 6.", {5, 6}), ("Missing loads: 5, 6, 7, 8.", {5, 6, 7, 8}),
            ("Missing loads: 1, 5, 6, 7.", {1, 5, 6, 7}), ("Loads 5 to 8 are missing.", set()),
            ("3 of 4 loads are missing.", set()),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(acceptance.named_loads(reason), loads)


@unittest.skipUnless(EVIDENCE.exists(), "The evidence of real containers is not published yet")
class PageTest(unittest.TestCase):
    def test_the_page_names_what_readers_saw_in_every_recorded_run(self):
        page = release_page()
        evidence = acceptance.unpack(page["evidence"])
        self.assertEqual([len(cases) for cases in page["summaries"]["designs"]], [8] * 16)
        told = iter(acceptance.stories(evidence))
        for summary in [*(case for cases in page["summaries"]["designs"] for case in cases),
                        *page["summaries"]["stories"]]:
            story = next(told)
            self.assertEqual([page["views"][view] for view in summary["views"]], [step["view"] for step in story.steps])
            self.assertEqual(summary["wrong_steps"],
                             [step["step"] for step in story.steps if step["view"] not in page["whole"]])
        self.assertIsNone(next(told, None))
        for run, views in zip(evidence["maps"], page["summaries"]["maps"], strict=True):
            self.assertEqual([[page["views"][view] for view in point] for point in views],
                             [point["views"] for point in acceptance.crash_points(run)])


class NamesTest(unittest.TestCase):
    """The names of what readers saw decide every check."""

    def test_whole_builds_have_the_name_of_their_window(self):
        self.assertEqual([describe(built(step)) for step in range(1, 5)], [WINDOW_1, INCOMPLETE, WINDOW_2, WINDOW_2])
        self.assertEqual(describe({}), NOTHING)

    def test_other_contents_are_told_apart(self):
        first, second = built(1), built(3)
        award, *others = second["fct_award"]
        for name, tables, wanted in (
            ("changed points", {**second, "fct_award": [{**award, "points": 99}, *others]}, CHANGED),
            ("new awards beside old totals", {**second, "team_points": first["team_points"]}, MIXTURE),
            ("a table that is missing", {name: rows for name, rows in first.items() if name != "team_points"}, MIXTURE),
            ("half a line", {**first, "dim_date": [*first["dim_date"][:3], {"unreadable": '{"date'}]}, MIXTURE),
            ("a lost award", {**second, "fct_award": others}, MIXTURE),
            ("a key without a player", {**second, "fct_award": [{**award, "player_key": "x"}, *others]}, MIXTURE),
            ("an invented award", {**second, "fct_award": [{**award, "event_id": "Z"}]}, OTHER),
            ("rows of another kind", {**second, "fct_award": [{"total": 1}]}, OTHER),
        ):
            with self.subTest(contents=name):
                self.assertEqual(describe(tables), wanted)


class ProgramTest(unittest.TestCase):
    """What no recorded run shows, because the warehouse always sends tables that fit together."""

    def setUp(self):
        self.store = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.note, *_ = read_lines(project_files()[acceptance.NOTES])
        self.pages = read_lines(project_files()[acceptance.PAGES])[:4]

    def prepare(self, tables):
        return program.prepare(self.store, note=self.note, arrived=self.pages, tables=tables,
                               window_check="source_note", report=lambda *_, **__: None)

    def publish(self, artifact, after=None):
        program.publish(self.store, artifact=artifact, after=after, artifact_check="approved_digest", switch="pointer",
                        report=lambda *_, **__: None)

    def test_tables_that_contradict_each_other_are_not_approved(self):
        tables = built(1)
        awards = tables["fct_award"]
        for change in ({"fct_award": [awards[0], *awards]}, {"team_points": []}, {"dim_player": []}):
            with self.subTest(change=list(change)), self.assertRaisesRegex(program.Refused, "tests of window 1 failed"):
                self.prepare({**tables, **change})
        self.assertEqual([*(self.store / "approved").iterdir()], [])

    def test_an_artifact_that_nobody_approved_is_refused(self):
        artifact = self.prepare(built(1))
        (self.store / "approved" / f"{artifact}.json").unlink()
        with self.assertRaisesRegex(program.Refused, "Nobody has approved"):
            self.publish(artifact)

    def test_an_edited_ledger_does_not_help(self):
        artifact = self.prepare(built(1))
        folder, ledger = self.store / "artifacts" / artifact, self.store / "approved" / f"{artifact}.json"
        (folder / "quarantine.jsonl").write_bytes(b"{}\n")
        changed = json.loads(ledger.read_bytes())
        changed["files"]["quarantine.jsonl"] = {"sha256": program.digest(b"{}\n"), "rows": 1}
        ledger.write_bytes(program.canonical(changed))
        (folder / "manifest.json").write_bytes(program.canonical(changed))
        with self.assertRaisesRegex(program.Refused, "The ledger of the artifact .* has changed"):
            self.publish(artifact)
        self.assertEqual(self.prepare(built(1)), artifact)
        self.publish(artifact)

    def test_whatever_lies_in_the_place_of_a_file_is_refused_and_repaired(self):
        artifact = self.prepare(built(1))
        folder, ledger = self.store / "artifacts" / artifact, self.store / "approved" / f"{artifact}.json"

        def replace_by_folder(path):
            path.unlink()
            (path / "inner").mkdir(parents=True)

        def replace_by_link(path):
            path.rename(self.store / "elsewhere")
            path.symlink_to(self.store / "elsewhere")

        for name, damage in {
            "folder for a table": lambda: replace_by_folder(folder / "dim_date.jsonl"),
            "link for a table": lambda: replace_by_link(folder / "dim_date.jsonl"),
            "folder for the manifest": lambda: replace_by_folder(folder / "manifest.json"),
            "folder for the ledger": lambda: replace_by_folder(ledger),
            "file for the artifact": lambda: (folder.rename(self.store / "away"), folder.write_text("x")),
        }.items():
            with self.subTest(damage=name):
                damage()
                with self.assertRaisesRegex(program.Refused, "has changed"):
                    self.publish(artifact)
                self.assertEqual(self.prepare(built(1)), artifact)
                program.check_artifact(self.store, artifact, "approved_digest")

    def test_a_damaged_pointer_is_no_empty_store(self):
        artifact = self.prepare(built(1))
        for body in ("", "[]", "{}", '{"release": 1'):
            with self.subTest(pointer=body):
                (self.store / "served/current.json").write_text(body)
                with self.assertRaises(program.Refused):
                    self.publish(artifact)
                self.assertEqual((self.store / "served/current.json").read_text(), body)

    def test_an_additional_file_is_a_change_and_packaging_removes_it(self):
        artifact = self.prepare(built(1))
        (self.store / "artifacts" / artifact / "notes.txt").write_text("x")
        with self.assertRaisesRegex(program.Refused, "notes.txt"):
            self.publish(artifact)
        self.assertEqual(self.prepare(built(1)), artifact)
        self.publish(artifact)

    def test_the_first_release_has_nothing_to_go_back_to(self):
        self.publish(self.prepare(built(1)))
        for release, reason in ((1, "no release before"), (7, "not the current one")):
            with self.assertRaisesRegex(program.Refused, reason):
                program.restore(self.store, withdraw=release, tables={}, restore="kept_artifact", switch="pointer",
                                artifact_check="approved_digest", report=lambda *_, **__: None)


@slow
class EvidenceTest(LocalCase):
    def setUp(self):
        super().setUp()
        self.evidence = json.loads(whole_evidence())

    def changed(self, change):
        """Change a copy and seal it again, so that the digest of the whole file cannot be what notices."""
        evidence = json.loads(json.dumps(acceptance.unpack(self.evidence)))
        change(evidence)
        return acceptance.sealed(acceptance.pack(evidence))

    @unittest.skipUnless(EVIDENCE.exists(), "The evidence of real containers is not published yet")
    def test_published_evidence_is_complete_and_current(self):
        evidence = json.loads(EVIDENCE.read_text())
        acceptance.validate_evidence(evidence)
        self.assertNotRegex(json.dumps(evidence), r"/Users/|/home/|/Volumes/|/private/|/var/|/tmp/")

    def test_a_complete_recording_passes(self):
        acceptance.validate_evidence(self.evidence)
        self.assertNotRegex(json.dumps(self.evidence), r"/Users/|/home/|/Volumes/|/private/|/var/|/tmp/")
        self.assertEqual({*self.evidence["designs"][0]["request"]} - {"mode"}, {*CHOICES} - {*acceptance.FAULTS})
        self.assertEqual(acceptance.sealed(acceptance.pack(acceptance.unpack(self.evidence))), self.evidence)

    # Ways to find a part of the evidence. The first story has every fault, the first crash map switches a pointer.

    def step(self, evidence, phase, command=None, story=0, place=-1):
        return [step for step in evidence["stories"][story]["datasets"]["seen"]
                if step["phase"] == phase and command in (None, step["command"])][place]

    def entry(self, evidence, event, story=0, **facts):
        return next(entry for entry in evidence["stories"][story]["datasets"]["timeline"]
                    if entry["event"] == event and facts.items() <= entry.items())

    def point(self, evidence, switch=0, **facts):
        points = evidence["maps"][switch]["datasets"]["crash_map"]
        return next(point for point in points if facts.items() <= point.items())

    def test_each_observation_matters_to_a_check(self):
        rows = lambda e, story=0: e["stories"][story]["datasets"]
        first = lambda e: self.step(e, "window_1", "publish")
        end = {"phase": "restore", "change": "end"}
        half = lambda e: next(point for point in e["maps"][0]["datasets"]["crash_map"] if point["half"])
        refusal = lambda e, phase: self.entry(e, "refused", phase=phase)
        built = lambda e: e["warehouse"][0]["datasets"]["builds"][3]

        trial = lambda e: e["damages"][0]["datasets"]
        tried = lambda e, phase, place=0: [step for step in trial(e)["seen"] if step["phase"] == phase][place]

        def touch(evidence, step, path, datasets):
            datasets["timeline"].append({"step": step["step"], "phase": step["phase"], "actor": "file system",
                                         "event": "change", "change": "open", "number": 1, "paths": [path]})

        def repair(evidence, **killed):
            point = next(point for point in evidence["maps"][0]["datasets"]["crash_map"]
                         if point["phase"] == "repair" and point["number"] == 2)
            point["killed"].update(killed)

        def harmless(evidence):
            seen = evidence["designs"][8]["datasets"]["seen"]
            for step in seen:
                if step["phase"] == "window_2_early":
                    step.update(content=seen[1]["content"])

        changes = {
            "accepted incomplete window": ("incomplete", lambda e: self.step(e, "window_2_early").update(status=0)),
            "refusal without the loads": ("incomplete", lambda e: refusal(e, "window_2_early").update(reason="No.")),
            "refusal with a wrong load": ("incomplete", lambda e: self.entry(e, "refused", story=1).update(
                reason="Changed loads: 7.")),
            "released incomplete window": ("incomplete", lambda e: self.step(e, "window_2_early").update(release=2)),
            "harmless last load": ("incomplete", harmless),
            "approved incomplete window": ("incomplete", lambda e: touch(
                e, self.step(e, "window_2_early"), "approved/x.json", rows(e))),
            "accepted damage": ("changed_artifact", lambda e: tried(e, "damaged_next", 4).update(status=0)),
            "accepted damage of the current release": ("changed_artifact", lambda e: tried(
                e, "damaged_current").update(status=0)),
            "damage without a name": ("changed_artifact", lambda e: next(
                entry for entry in trial(e)["timeline"] if entry["event"] == "refused"
                and entry["phase"] == "damaged_next").update(reason="No.")),
            "damage that nobody tried": ("changed_artifact", lambda e: next(
                entry for entry in trial(e)["timeline"] if entry["event"] == "changed").update(kind="fitting")),
            "failed release after a restore": ("previous", lambda e: tried(e, "after_restore").update(status=3)),
            "approved contradiction": ("served", lambda e: tried(e, "contradiction").update(status=0)),
            "late command that released": ("repeated", lambda e: tried(e, "late_release").update(release=3)),
            "missing late command": ("repeated", lambda e: trial(e).update(seen=[
                step for step in trial(e)["seen"] if step["phase"] != "late_withdrawn"])),
            "moment with a changed previous artifact": ("changed_previous", lambda e: touch(
                e, tried(e, "damaged_previous"), "served/current.json", trial(e))),
            "half repaired artifact": ("every_kill", lambda e: repair(
                e, content=rows(e)["seen"][1]["content"])),
            "other release during a repair": ("every_kill", lambda e: repair(e, release=1)),
            "accepted changed artifact": ("changed_artifact", lambda e: self.step(
                e, "window_2", "publish", place=0).update(status=0)),
            "nobody changed it": ("changed_artifact", lambda e: self.entry(e, "changed").update(event="looked")),
            "refusal without the file": ("changed_artifact", lambda e: refusal(e, "window_2").update(reason="No.")),
            "changed points that readers saw": ("served", lambda e: [
                row["row"].update(points=99) for row in rows(e)["contents"]
                if row["table"] == "fct_award" and row["row"]["event_id"] == "E"]),
            "lost row": ("served", lambda e: rows(e)["contents"].pop()),
            "pointer to another window": ("served", lambda e: self.step(e, "window_2").update(window=1)),
            "other bytes after the restore": ("previous", lambda e: self.step(
                e, "restore")["files"].update(dim_date="0")),
            "old number after the restore": ("previous", lambda e: self.step(e, "restore").update(release=1)),
            "failed restore": ("previous", lambda e: self.step(e, "restore").update(status=3)),
            "missing kill": ("every_kill", lambda e: e["maps"][0]["datasets"]["crash_map"].pop(9)),
            "missing end of the map": ("every_kill", lambda e: e["maps"][0]["datasets"]["crash_map"].pop()),
            "process that survived": ("every_kill", lambda e: self.point(e, number=2).update(status=0)),
            "kill at another place": ("every_kill", lambda e: self.point(e, number=2).update(
                killed_before=["open", []])),
            "whole file after half a write": ("every_kill", lambda e: half(e).update(bytes=9999)),
            "nothing after a kill": ("every_kill", lambda e: self.point(
                e, phase="restore")["killed"].update(release=None)),
            "file left behind": ("every_kill", lambda e: self.point(e, **end).update(leftovers=["staging/x"])),
            "repeat that changes files": ("every_kill", lambda e: self.point(e, **end).update(repeated_changes=1)),
            "toggled restore": ("every_kill", lambda e: self.point(e, **end)["successor"].update(release=4)),
            "failed successor": ("every_kill", lambda e: self.point(e, **end)["successor"].update(status=1)),
            "copy without a mixture": ("every_kill", lambda e: [
                point["killed"].update(content=point["successor"]["content"])
                for point in e["maps"][1]["datasets"]["crash_map"] if point["command"] == "publish"]),
            "missing case": ("every_choice", lambda e: e["designs"][3]["datasets"].update(
                seen=[step for step in e["designs"][3]["datasets"]["seen"] if step["case"] != 5])),
            "survived crash": ("every_choice", lambda e: next(step for step in e["designs"][0]["datasets"]["seen"]
                                                              if step["status"] == -9).update(status=0)),
            "additional step": ("every_choice", lambda e: rows(e)["seen"].append(
                {**self.step(e, "restore_again"), "step": 99})),
            "changed file in a repeat": ("repeated", lambda e: rows(e)["timeline"].append(
                {**self.entry(e, "change"), "step": self.step(e, "restore_again")["step"]})),
            "new release in a repeat": ("repeated", lambda e: self.step(e, "window_2_again").update(release=3)),
            "restored changed artifact": ("changed_previous", lambda e: self.step(
                e, "restore", story=2).update(status=0)),
            "changed previous artifact that readers saw": ("changed_previous", lambda e: self.step(
                e, "restore_again", story=2).update(content=first(e)["content"])),
            "other row in the warehouse": ("artifacts_come", lambda e: e["warehouse"][0]["datasets"]["states"].pop()),
            "failed test in the warehouse": ("artifacts_come", lambda e: built(e).update(failed_tests=["x"])),
            "other builds in the warehouse": ("artifacts_come", lambda e: built(e).update(last_load=8)),
        }
        self.assertEqual({next(check.__name__ for check in acceptance.CHECKS if check.__name__.startswith(name))
                          for name, _ in changes.values()}, {check.__name__ for check in acceptance.CHECKS})
        for name, (check, change) in changes.items():
            with self.subTest(change=name):
                problems = acceptance.assess(acceptance.unpack(self.changed(change)))
                failed = [name for name, found in problems.items() if found]
                self.assertTrue(any(name.startswith(check) for name in failed), failed)

    def test_the_words_of_the_program_do_not_count(self):
        def invent(evidence):
            for run in [*evidence["designs"], *evidence["maps"], *evidence["damages"], *evidence["stories"]]:
                run["datasets"]["timeline"] = [
                    {**entry, "event": "refused", "reason": "loads 1, 2"} if entry["actor"] == "release" else entry
                    for entry in run["datasets"]["timeline"]]

        problems = acceptance.assess(acceptance.unpack(self.changed(invent)))
        self.assertEqual({name: found for name, found in problems.items() if found}, {})

    def test_records_that_do_not_fit_together_block_the_build(self):
        record = lambda e, name="designs", number=0: e[name][number]["attempt"]["manifest"]
        other = "sha256:" + "0" * 64

        def swap(evidence):
            first, second = evidence["designs"][0], evidence["designs"][5]
            first["attempt"], second["attempt"] = second["attempt"], first["attempt"]

        changes = {
            "missing design": lambda e: e["designs"].pop(), "missing map": lambda e: e["maps"].pop(),
            "missing damages": lambda e: e["damages"].pop(),
            "another request": lambda e: e["stories"][1]["request"].update(changed_load=False),
            "older checks": lambda e: e["host"].update(code=other),
            "another runner": lambda e: record(e)["code"].update(runner_digest=other),
            "another program": lambda e: record(e, "maps")["code"].update(digest=other),
            "another image": lambda e: record(e)["dependencies"].update(image=f"python@{other}"),
            "another dbt": lambda e: record(e, "warehouse")["dependencies"]["packages"].update({"dbt-core": "0"}),
            "another warehouse": lambda e: record(e, "warehouse")["code"].update(digest=other),
            "leftover container": lambda e: e["maps"][0]["attempt"]["cleanup"].update(container_removed=False),
            "swapped runs": swap,
            "one run for two requests": lambda e: record(e).update(run_id=record(e, number=1)["run_id"]),
            "another seed": lambda e: record(e).update(seed=7),
            "another output": lambda e: record(e)["output"].update(digest=other),
            "changed words of the program": lambda e: self.entry(e, "released").update(release=5),
        }
        for name, change in changes.items():
            with self.subTest(change=name), self.assertRaises(ValueError):
                acceptance.validate_evidence(self.changed(change))
        self.evidence["rows"].append({})
        with self.assertRaisesRegex(ValueError, "edited"):
            acceptance.validate_evidence(self.evidence)

    def test_failed_checks_are_named_and_write_no_evidence(self):
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / "evidence.json"
        evidence = self.changed(lambda e: self.step(e, "restore", story=2).update(status=0))
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(acceptance, "record", return_value=evidence),
              patch.object(sys, "argv", ["acceptance", "--output", str(target)]),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop):
            acceptance.main()
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("FAIL  changed_previous_artifact_is_refused", out.getvalue())
        self.assertIn("The changed artifact was not refused by name: status 0", err.getvalue())
        self.assertFalse(target.exists())

    def test_unusable_engine_is_named_by_the_check(self):
        docker = FakeDocker(self, create_error="No such image")
        result = subprocess.run([sys.executable, "-m", "release.acceptance"], cwd=ROOT, timeout=300,
                                env=docker.environment, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("The check could not finish.", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
