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
from hashlib import sha256
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from lakehouse.runner.server import LABS, NotebookHandler, open_lab
from release import acceptance
from release.lab import CHOICES, ReleaseLab, project_files
from release.project import release as program
from release.reconcile import CHANGED, INCOMPLETE, MIXTURE, NOTHING, OTHER, TABLES, WINDOW_1, WINDOW_2
from release.reconcile import contents_of, describe, judge
from scripts.build_site import release_page
from tests.release_support import LocalCase, local, slow, whole_evidence
from tests.workspace_support import ROOT, FakeDocker, complete, guest
from warehouse.lab import read_lines
from workspace_runner import runs
from workspace_runner.manifest import rows_digest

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
                             [step["step"] for step in ReleaseLab.summary(None, {}, {
                                 **story.datasets, "seen": story.steps})["steps"]
                              if step["view"] not in page["whole"] or step["misfit"]])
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
        stranger = next(version["player_key"] for version in first["dim_player"]
                        if version["player"] != first["fct_award"][0]["player"])
        other_time = next(version["player_key"] for version in second["dim_player"]
                          if version["player"] == award["player"] and version["player_key"] != award["player_key"])
        for name, tables, wanted in (
            ("changed points", {**second, "fct_award": [{**award, "points": 99}, *others]}, CHANGED),
            ("new awards beside old totals", {**second, "team_points": first["team_points"]}, MIXTURE),
            ("a table that is missing", {name: rows for name, rows in first.items() if name != "team_points"}, MIXTURE),
            ("half a line", {**first, "dim_date": [*first["dim_date"][:3], {"unreadable": '{"date'}]}, OTHER),
            ("a line that says null", {**first, "dim_date": [*first["dim_date"], None]}, OTHER),
            ("a line with a list", {**first, "quarantine": [*first["quarantine"], []]}, OTHER),
            ("a number in half a release", {"dim_date": [7]}, OTHER),
            ("a lost award", {**second, "fct_award": others}, MIXTURE),
            ("a key without a player", {**second, "fct_award": [{**award, "player_key": "x"}, *others]}, MIXTURE),
            ("an invented award", {**second, "fct_award": [{**award, "event_id": "Z"}]}, OTHER),
            ("an award with the key of another player", {**first, "fct_award": [
                {**first["fct_award"][0], "player_key": stranger}, *first["fct_award"][1:]]}, MIXTURE),
            ("an award with an earlier key of its player", {**second, "fct_award": [
                {**award, "player_key": other_time}, *others]}, MIXTURE),
            ("two versions with one key", {**second, "dim_player": [
                {**version, "player_key": "x"} for version in second["dim_player"]]}, MIXTURE),
            ("an additional column", {**second, "dim_player": [
                {**version, "rank": 1} for version in second["dim_player"]]}, OTHER),
            ("rows of another kind", {**second, "fct_award": [{"total": 1}]}, OTHER),
        ):
            with self.subTest(contents=name):
                self.assertEqual(describe(tables), wanted)


    def test_a_table_without_lines_is_not_a_lost_table(self):
        seen = {"content": "a", "lines": {"dim_date": 0, "quarantine": 1}}
        contents = contents_of({"seen": [seen], "contents": [{"content": "a", "table": "quarantine", "row": None}]})
        self.assertEqual(contents, {"a": {"dim_date": [], "quarantine": [None]}})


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
            with self.subTest(change=list(change)), self.refused():
                self.prepare({**tables, **change})
        self.assertEqual([*(self.store / "approved").iterdir()], [])

    def test_an_artifact_that_nobody_approved_is_refused(self):
        artifact = self.prepare(built(1))
        (self.store / "approved" / f"{artifact}.json").unlink()
        with self.refused("ledger"):
            self.publish(artifact)

    def test_an_edited_ledger_does_not_help(self):
        artifact = self.prepare(built(1))
        folder, ledger = self.store / "artifacts" / artifact, self.store / "approved" / f"{artifact}.json"
        changed = json.loads(ledger.read_bytes())
        changed["files"]["quarantine.jsonl"] = {"sha256": program.digest(b"{}\n"), "rows": 1}
        for path, body in ((folder / "quarantine.jsonl", b"{}\n"), (ledger, program.canonical(changed)),
                           (folder / "manifest.json", program.canonical(changed))):
            self.overwrite(path, body)
        with self.refused("ledger"):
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
            "link for the artifact": lambda: (folder.rename(self.store / "moved"), folder.symlink_to(
                self.store / "moved")),
            "link that leads nowhere": lambda: (folder.rename(self.store / "gone"), folder.symlink_to("nowhere")),
        }.items():
            with self.subTest(damage=name):
                damage()
                with self.assertRaises(program.Refused) as caught:
                    self.publish(artifact)
                self.assertTrue(caught.exception.names)
                self.assertEqual(self.prepare(built(1)), artifact)
                program.check_artifact(self.store, artifact, "approved_digest")

    def test_readers_keep_what_a_link_leads_to_until_the_artifact_is_complete(self):
        """Somebody went back by hand. While packaging writes the artifact again, readers still need all tables."""
        artifact = self.prepare(built(1))
        folder, write, found = self.store / "artifacts" / artifact, program.write, []

        def look_and_write(path, body):
            found.append(sorted(path.name for path in folder.iterdir()))
            write(path, body)

        folder.rename(self.store / "moved")
        folder.symlink_to(self.store / "moved")
        with patch.object(program, "write", look_and_write):
            self.assertEqual(self.prepare(built(1)), artifact)
        self.assertEqual(found, [sorted([*(f"{name}.jsonl" for name in TABLES), "manifest.json"])] * 6)
        self.assertFalse(folder.is_symlink())
        self.publish(artifact)

    @staticmethod
    def overwrite(path, body):
        """Put other bytes in the place of a file. The program may have made it read-only."""
        path.unlink()
        path.write_bytes(body)

    def restore(self, withdraw):
        program.restore(self.store, withdraw=withdraw, tables={}, restore="kept_artifact", switch="pointer",
                        artifact_check="approved_digest", report=lambda *_, **__: None)

    def refused(self, *names):
        """Expect a refusal with exactly these names. Its text is for people."""
        @contextlib.contextmanager
        def expected():
            with self.assertRaises(program.Refused) as caught:
                yield
            self.assertEqual(caught.exception.names, [*names])

        return expected()

    def test_a_damaged_pointer_is_no_empty_store(self):
        artifact, path = self.prepare(built(1)), self.store / "served/current.json"
        self.publish(artifact)
        old = json.loads(path.read_bytes())
        unsealed = {name: value for name, value in old.items() if name != "seal"}
        self.assertEqual(old["seal"], program.digest(program.canonical(unsealed)))
        for body in ("", "null", "[]", "{}", "7", '{"release": 1', "[" * 100_000, json.dumps(unsealed),
                     json.dumps({**old, "release": 2}), json.dumps({**old, "seal": None}),
                     json.dumps({**old, "note": 1}), json.dumps(program.sealed({"release": 1, "digest": artifact}))):
            with self.subTest(pointer=body[:50]):
                path.write_text(body)
                for command in (lambda: self.publish(artifact), lambda: self.publish(artifact, 1),
                                lambda: self.restore(1)):
                    with self.refused("pointer"):
                        command()
                self.assertEqual(path.read_text(), body)

    def test_whatever_lies_in_the_place_of_the_pointer_is_no_empty_store(self):
        artifact, path = self.prepare(built(1)), self.store / "served/current.json"
        path.symlink_to(self.store / "nowhere")
        with self.refused("pointer"):
            self.publish(artifact)
        path.unlink()
        path.mkdir()
        with self.refused("pointer"):
            self.publish(artifact)
        path.rmdir()
        self.publish(artifact)

    def test_a_seal_is_no_signature(self):
        artifact, path = self.prepare(built(1)), self.store / "served/current.json"
        self.publish(artifact)
        pointer = {name: value for name, value in json.loads(path.read_bytes()).items() if name != "seal"}
        path.write_bytes(program.canonical(program.sealed({**pointer, "release": 7})))
        self.publish(artifact)
        self.assertEqual(json.loads(path.read_bytes())["release"], 7)

    def test_a_ledger_or_manifest_that_says_nothing_approves_nothing(self):
        artifact = self.prepare(built(1))
        for body in ("null", "[]", "7", "{}", "x", None):
            for path in (self.store / "approved" / f"{artifact}.json",
                         self.store / "artifacts" / artifact / "manifest.json"):
                path.unlink() if body is None else self.overwrite(path, body.encode())
            for check, name in (("approved_digest", "ledger"), ("own_manifest", "manifest.json")):
                with self.subTest(body=body, check=check), self.refused(name):
                    program.check_artifact(self.store, artifact, check)

    def test_an_additional_file_is_a_change_and_packaging_removes_it(self):
        artifact = self.prepare(built(1))
        (self.store / "artifacts" / artifact / "notes.txt").write_text("x")
        with self.refused("notes.txt"):
            self.publish(artifact)
        self.assertEqual(self.prepare(built(1)), artifact)
        self.publish(artifact)

    def test_the_first_release_has_nothing_to_go_back_to(self):
        self.publish(self.prepare(built(1)))
        for release in (1, 7):
            with self.subTest(release=release), self.refused():
                self.restore(release)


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

    @staticmethod
    def reseal(run):
        run["attempt"]["manifest"]["output"].update(
            digest=rows_digest(run["datasets"]), files=acceptance.output_files(run["datasets"]))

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
        later = lambda e: e["returns"][0]["datasets"]
        loads = lambda e: e["loads"][0]["datasets"]
        tried = lambda e, phase, place=0: [
            step for step in [*trial(e)["seen"], *later(e)["seen"]] if step["phase"] == phase][place]
        closing = lambda e, phase, place=0: [step for step in loads(e)["seen"] if step["phase"] == phase][place]
        calm = lambda e, phase, command="restore", kind="maps": next(
            step for step in e[kind][0]["datasets"]["seen"] if (step["phase"], step["command"]) == (phase, command))

        again = lambda e: e["retries"][0]["datasets"]
        hidden = lambda e, phase, place=0: [step for step in again(e)["seen"] if step["phase"] == phase][place]
        made = lambda e, phase: next(entry for entry in again(e)["timeline"]
                                     if (entry["event"], entry["phase"]) == ("changed", phase))

        def touch(evidence, step, path, datasets, change="open"):
            datasets["timeline"].append({"step": step["step"], "phase": step["phase"], "actor": "file system",
                                         "event": "change", "change": change, "number": 1, "paths": [path]})

        def repair(evidence, **killed):
            point = next(point for point in evidence["maps"][0]["datasets"]["crash_map"]
                         if point["phase"] == "repair" and point["number"] == 2)
            point["killed"].update(killed)

        def switched_early(evidence):
            point = self.point(evidence, phase="restore", number=1)
            point["killed"].update({name: value for name, value in point["successor"].items() if name != "status"})

        def damaged_again(evidence):
            points = [point for point in evidence["maps"][0]["datasets"]["crash_map"]
                      if (point["phase"], point["command"]) == ("repair", "prepare")]
            points[-1]["killed"].update(content=points[0]["killed"]["content"])

        def harmless(evidence):
            seen = evidence["designs"][8]["datasets"]["seen"]
            for step in seen:
                if step["phase"] == "window_2_early":
                    step.update(content=seen[1]["content"])

        changes = {
            "accepted incomplete window": ("incomplete", lambda e: self.step(e, "window_2_early").update(status=0)),
            "refusal without the loads": ("incomplete", lambda e: refusal(e, "window_2_early").update(names=[])),
            "refusal with a wrong load": ("incomplete", lambda e: self.entry(e, "refused", story=1).update(
                names=[7])),
            "refusal with a load too many": ("incomplete", lambda e: refusal(e, "window_2_early")["names"].append(8)),
            "accepted window with one bad load": ("incomplete", lambda e: next(
                step for step in loads(e)["seen"] if step["phase"] == "window_1_load").update(status=0)),
            "load that nobody tried": ("incomplete", lambda e: next(
                entry for entry in loads(e)["timeline"] if entry["event"] == "failed").update(load=2)),
            "whole window that was never released": ("incomplete", lambda e: loads(e)["seen"].remove(
                closing(e, "window_2", -1))),
            "released incomplete window": ("incomplete", lambda e: self.step(e, "window_2_early").update(release=2)),
            "harmless last load": ("incomplete", harmless),
            "approved incomplete window": ("incomplete", lambda e: touch(
                e, self.step(e, "window_2_early"), "approved/x.json", rows(e))),
            "combination of loads that nobody tried": ("incomplete", lambda e: loads(e)["timeline"].remove(next(
                entry for entry in loads(e)["timeline"] if entry["event"] == "failed" and entry["kind"] == "edited"))),
            "accepted hidden change before the first release": ("changed_artifact", lambda e: hidden(
                e, "hidden_first").update(status=0)),
            "accepted second try": ("changed_artifact", lambda e: hidden(e, "hidden_next", 1).update(status=0)),
            "accepted second try of a restore": ("changed_previous", lambda e: hidden(
                e, "hidden_previous", 1).update(status=0)),
            "hidden change that nobody made": ("changed_artifact", lambda e: made(e, "hidden_current").update(
                kind="stray")),
            "hidden change that readers saw too early": ("changed_artifact", lambda e: hidden(
                e, "hidden_next").update(content=hidden(e, "window_2")["content"])),
            "damaged release that stopped the next one": ("previous", lambda e: hidden(
                e, "left_by_release").update(status=3)),
            "damaged release that stopped a restore": ("previous", lambda e: hidden(
                e, "left_by_restore", 2).update(status=1)),
            "whole release that somebody left": ("previous", lambda e: made(e, "left_by_restore").update(
                event="looked")),
            "another artifact for rows in another order": ("repeated", lambda e: touch(
                e, hidden(e, "window_2_prepared_again"), "artifacts/x", again(e))),
            "late command that reported success": ("repeated", lambda e: tried(e, "late_release").update(status=0)),
            "repeated restore that was refused": ("repeated", lambda e: tried(
                e, "withdraw_5_again").update(status=3)),
            "artifact that nobody wrote": ("previous", lambda e: rows(e).update(timeline=[
                entry for entry in rows(e)["timeline"] if "artifacts/" not in str(entry.get("paths"))])),
            "first release that was gone at the end": ("served", lambda e: tried(e, "first_again").update(status=3)),
            "pointer that took its place without its bytes": ("every_kill", lambda e: next(
                entry for entry in e["maps"][0]["datasets"]["timeline"] if entry["event"] == "change"
                and entry["paths"][-1] == "served/current.json").update(bytes=0)),
            "switch before its time": ("every_kill", switched_early),
            "repair without an approval": ("every_kill", lambda e: repair(e, ledger=None)),
            "damage after a finished repair": ("every_kill", damaged_again),
            "table that was written in its place": ("every_kill", lambda e: touch(
                e, tried(e, "damaged_current", 1), "artifacts/x/dim_date.jsonl", trial(e))),
            "artifact that was taken away from its readers": ("every_kill", lambda e: touch(
                e, step := tried(e, "damaged_current", 1), f"artifacts/{step['digest'][:12]}", trial(e), "rmdir")),
            "old artifact that was removed": ("every_kill", lambda e: touch(
                e, tried(e, "damaged_current", 1), "artifacts/x", trial(e), "rmdir")),
            "artifact that took its place without its bytes": ("every_kill", lambda e: next(
                entry for entry in e["maps"][0]["datasets"]["timeline"] if entry["event"] == "change"
                and entry["change"] == "rename").update(bytes=0)),
            "accepted wrong release": ("repeated", lambda e: tried(e, "wrong_next", 3).update(status=0)),
            "wrong release that nobody named": ("repeated", lambda e: next(
                entry for entry in trial(e)["timeline"] if entry["event"] == "named").update(release=5)),
            "accepted damage of a withdrawn window": ("changed_artifact", lambda e: tried(
                e, "damaged_withdrawn").update(status=0)),
            "accepted damage before a later restore": ("changed_previous", lambda e: tried(
                e, "damaged_withdraw_5").update(status=0)),
            "approved contradiction in window 2": ("served", lambda e: closing(
                e, "contradiction_2").update(status=0)),
            "contradiction that was approved when somebody tried it again": ("served", lambda e: closing(
                e, "contradiction_1", 1).update(status=0)),
            "contradiction that was approved after a right window": ("served", lambda e: closing(
                e, "contradiction_2_late", 13).update(status=0)),
            "contradiction that readers saw": ("served", lambda e: closing(
                e, "contradiction_2_late").update(content=first(e)["content"])),
            "accepted bad load after the whole window": ("incomplete", lambda e: closing(
                e, "window_2_late_load", 7).update(status=0)),
            "damage of another window": ("changed_previous", lambda e: [
                entry.update(artifact=tried(e, "damaged_current")["digest"][:12]) for entry in trial(e)["timeline"]
                if entry["event"] == "changed" and entry["phase"] == "damaged_previous"]),
            "damaged pointer that was whole": ("changed_artifact", lambda e: tried(e, "pointer_next").update(
                pointer=tried(e, "window_1", 1)["pointer"])),
            "changed artifact in a refused release": ("changed_artifact", lambda e: touch(
                e, tried(e, "damaged_next"), "artifacts/x/dim_date.jsonl", trial(e))),
            "damaged release that nobody left": ("previous", lambda e: next(
                entry for entry in later(e)["timeline"] if entry["event"] == "changed"
                and entry["phase"] == "withdraw_6").update(event="looked")),
            "new pointer that nobody announced": ("previous", lambda e: trial(e).update(timeline=[
                entry for entry in trial(e)["timeline"] if entry["actor"] != "file system"])),
            "finished restore that shows the other window": ("every_kill", lambda e: calm(e, "restore").update(
                content=calm(e, "window_2", "publish")["content"])),
            "finished release without a manifest": ("served", lambda e: calm(e, "restore").update(manifest=None)),
            "finished release without an approval": ("served", lambda e: calm(e, "restore", kind="errors").update(
                ledger=None)),
            "kill that left no manifest": ("every_kill", lambda e: self.point(e, phase="restore")["killed"].update(
                manifest=None)),
            "kill of a story that left no approval": ("served", lambda e: next(
                step for step in e["stories"][0]["datasets"]["seen"] if step["status"] < 0).update(ledger=None)),
            "kill where a change should have failed": ("every_kill", lambda e: e["errors"][0]["datasets"][
                "crash_map"][0].update(status=-9)),
            "refusal where a change has failed": ("every_kill", lambda e: e["errors"][0]["datasets"][
                "crash_map"][0].update(status=3)),
            "file that was written in its place": ("every_kill", lambda e: next(
                entry for entry in e["maps"][0]["datasets"]["timeline"] if entry["event"] == "change"
                and entry["change"] == "open").update(paths=["artifacts/x/dim_date.jsonl"])),
            "kill after a later restore": ("every_kill", lambda e: self.point(
                e, phase="withdraw_5")["killed"].update(release=None)),
            "accepted damage": ("changed_artifact", lambda e: tried(e, "damaged_next", 4).update(status=0)),
            "accepted damage of the current release": ("changed_artifact", lambda e: tried(
                e, "damaged_current").update(status=0)),
            "damage without a name": ("changed_artifact", lambda e: next(
                entry for entry in trial(e)["timeline"] if entry["event"] == "refused"
                and entry["phase"] == "damaged_next").update(names=["ledger"])),
            "accepted damaged pointer": ("changed_artifact", lambda e: tried(e, "pointer_next").update(status=0)),
            "restore with a damaged pointer": ("changed_previous", lambda e: tried(
                e, "pointer_current", 1).update(status=0)),
            "damaged pointer without a name": ("changed_previous", lambda e: next(
                entry for entry in later(e)["timeline"] if entry["event"] == "refused"
                and entry["phase"] == "pointer_restored").update(names=[])),
            "damaged pointer that nobody tried": ("changed_artifact", lambda e: next(
                entry for entry in trial(e)["timeline"] if entry["event"] == "changed"
                and entry["phase"] == "pointer_next").update(kind="cut")),
            "withdrawn restore that brings the wrong release": ("previous", lambda e: tried(
                e, "withdraw_5").update(content=tried(e, "withdraw_4")["content"])),
            "other bytes after a later restore": ("previous", lambda e: tried(
                e, "withdraw_6")["files"].update(dim_date="0")),
            "repeat that names another artifact": ("repeated", lambda e: self.step(
                e, "window_2_again").update(digest="0")),
            "damage that nobody tried": ("changed_artifact", lambda e: next(
                entry for entry in trial(e)["timeline"] if entry["event"] == "changed").update(kind="fitting")),
            "failed release after a restore": ("previous", lambda e: tried(e, "after_restore").update(status=3)),
            "approved contradiction": ("served", lambda e: closing(e, "contradiction_1").update(status=0)),
            "late command that released": ("repeated", lambda e: tried(e, "late_release").update(release=3)),
            "missing late command": ("repeated", lambda e: later(e).update(seen=[
                step for step in later(e)["seen"] if step["phase"] != "late_withdrawn"])),
            "moment with a changed previous artifact": ("changed_previous", lambda e: touch(
                e, tried(e, "damaged_previous"), "served/current.json", trial(e))),
            "half repaired artifact": ("every_kill", lambda e: repair(
                e, content=rows(e)["seen"][1]["content"])),
            "other release during a repair": ("every_kill", lambda e: repair(e, release=1)),
            "accepted changed artifact": ("changed_artifact", lambda e: self.step(
                e, "window_2", "publish", place=0).update(status=0)),
            "nobody changed it": ("changed_artifact", lambda e: self.entry(e, "changed").update(event="looked")),
            "refusal without the file": ("changed_artifact", lambda e: refusal(e, "window_2").update(names=["ledger"])),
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
            "repeat that failed": ("every_kill", lambda e: self.point(e, **end)["repeated"].update(status=3)),
            "successor whose first command failed": ("every_kill", lambda e: self.point(
                e, command="prepare", number=2).update(successor_ends=[1, 0])),
            "repeat whose first command failed": ("every_kill", lambda e: self.point(
                e, command="prepare", number=2).update(repeated_ends=[1, 0])),
            "line that says null": ("served", lambda e: rows(e)["contents"].append(
                {"content": first(e)["content"], "table": "dim_date", "row": None})),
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
            "other points in the last tables of the warehouse": ("artifacts_come", lambda e: e["warehouse"][0][
                "datasets"].update(fct_award=[{"points": 9999}])),
            "lost totals of the warehouse": ("artifacts_come", lambda e: e["warehouse"][0]["datasets"].update(
                team_points=[])),
            "another number of a build": ("artifacts_come", lambda e: e["warehouse"][0]["datasets"]["states"][0][
                "row"].update(build=77)),
            **{f"other {name} in a build": ("artifacts_come", lambda e, name=name: built(e).update({name: ["x"]}))
               for name in ("moves", "pages", "found", "views", "killed_before")},
            "other builds in the warehouse": ("artifacts_come", lambda e: built(e).update(last_load=8)),
        }
        meant = {name: next(check for check in acceptance.CHECKS if check.__name__.startswith(start))
                 for name, (start, _) in changes.items()}
        self.assertEqual({*meant.values()}, {*acceptance.CHECKS})
        whole = json.dumps(acceptance.unpack(self.evidence))
        for name, (_, change) in changes.items():
            with self.subTest(change=name):
                evidence = json.loads(whole)
                change(evidence)
                self.assertTrue([*meant[name](evidence)])

    def test_the_words_of_the_program_do_not_count(self):
        def invent(evidence):
            said = {"event": "refused", "reason": "loads 1, 2", "names": [1, 2]}
            for run in [run for name in acceptance.PLAN if name != "warehouse" for run in evidence[name]]:
                run["datasets"]["timeline"] = [{**entry, **said} if entry["actor"] == "release" else entry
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
            "missing damages": lambda e: e["damages"].pop(), "missing loads": lambda e: e["loads"].pop(),
            "missing returns": lambda e: e["returns"].pop(), "missing retries": lambda e: e["retries"].pop(),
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
            "another machine": lambda e: record(e)["dependencies"].update(machine="other"),
            "another revision": lambda e: record(e)["code"].update(revision="0" * 40),
            "another revision of the warehouse": lambda e: record(e, "warehouse")["code"].update(revision="0" * 40),
            "another image of the warehouse": lambda e: record(e, "warehouse")["dependencies"].update(
                image=f"other@{other}"),
            "a seed among the parameters": lambda e: record(e, "stories").update(
                seed=4242, parameters={**record(e, "stories")["parameters"], "seed": 42}),
            "a seed among the parameters of the warehouse": lambda e: record(e, "warehouse")["parameters"].update(
                seed=record(e, "warehouse")["seed"]),
            "another name of a project": lambda e: record(e).update(project_id="other"),
            "more memory": lambda e: record(e)["limits"].update(memory_mb=100),
            "another reason": lambda e: e["designs"][0]["attempt"].update(reason="other"),
        }
        for name, change in changes.items():
            with self.subTest(change=name), self.assertRaises(ValueError):
                acceptance.validate_evidence(self.changed(change))
        self.evidence["rows"].append({})
        with self.assertRaisesRegex(ValueError, "edited"):
            acceptance.validate_evidence(self.evidence)

    def test_an_edit_of_any_kind_of_field_is_rejected(self):
        """Edit one field of each kind, and compute the digests of the output again. Only other rows can reveal it."""
        def trusted(dataset, actor, event, *path):
            """Name the fields that nothing else in the evidence reveals, as the README does."""
            return (dataset == "timeline" and (
                        actor == "release" or path[-1] == "reason"
                        or event in ("change", "wrote") and path[3] in ("change", "paths", "bytes"))
                    or dataset == "crash_map" and (path[3] == "left" or path[3:5] == ("killed_before", 1)))

        def fields(value, path=()):
            """Yield the path of each value. All items of a list are of one kind."""
            if value and isinstance(value, (dict, list)):
                for name, inner in value.items() if isinstance(value, dict) else [(0, value[0])]:
                    yield from fields(inner, (*path, name))
            else:
                yield path

        def other(value):
            if isinstance(value, bool) or value is None:
                return not value
            return value + (1 if isinstance(value, int) else "0" if isinstance(value, str) else ["x"])

        def rejected(name, run, kind):
            self.reseal(run)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                acceptance.validate_run(name, run)
                if any(acceptance.assess({**dict.fromkeys(acceptance.PLAN, ()), name: [run]}).values()):
                    raise ValueError("A check has failed.")

        evidence, kinds = acceptance.unpack(self.evidence), set()
        for name in set(acceptance.PLAN) - {"warehouse"}:
            run = evidence[name][0]
            acceptance.validate_run(name, run)
            for dataset, rows in run["datasets"].items():
                for row in rows:
                    about = (dataset, *(row.get(part) for part in ("actor", "event", "kind", "table", "change")))
                    for path in fields(row):
                        if (*about, *path) in kinds or trusted(*about, *path):
                            continue
                        kinds.add((*about, *path))
                        *way, last = path
                        place = functools.reduce(lambda value, part: value[part], way, row)
                        right = place[last]
                        place[last] = {"x": 1} if right == {} else other(right)
                        rejected(name, run, (*about, *path))
                        place[last] = right
                rejected_row = rows.pop()
                rejected(name, run, (dataset, "lost row"))
                rows += [rejected_row, rejected_row]
                rejected(name, run, (dataset, "row that is there twice"))
                rows.pop()
            self.reseal(run)
            acceptance.validate_run(name, run)
        self.assertLessEqual({("seen", *[None] * 5, "digest"), ("seen", *[None] * 5, "files", "dim_date"),
                              ("seen", *[None] * 5, "lines", "dim_date"), ("seen", *[None] * 5, "seal")}, kinds)
        self.assertGreater(len(kinds), 200)

    def test_the_edits_of_the_reviewer_are_rejected(self):
        def edit(evidence, name, change):
            change(evidence)
            self.reseal(evidence[name][0])

        tables = lambda e: e["warehouse"][0]["datasets"]
        turn = lambda rows: rows.insert(0, rows.pop())

        def turn_both(evidence):
            """Change the order of the last table, and that of the state behind it."""
            states, days = tables(evidence)["states"], tables(evidence)["dim_date"]
            days.reverse()
            places = [place for place, row in enumerate(states) if (row["step"], row["table"]) == (4, "dim_date")]
            for place, day in zip(places, days, strict=True):
                states[place]["row"] = day

        for name, change in (
            ("maps", lambda e: e["maps"][0]["datasets"]["crash_map"][0]["repeated"].update(status=3)),
            ("stories", lambda e: self.step(e, "restore_again")["files"].update(dim_date="0" * 64)),
            ("stories", lambda e: self.step(e, "window_2_again").update(digest="0" * 64)),
            ("warehouse", lambda e: tables(e)["dim_date"].reverse()),
            ("warehouse", lambda e: turn(tables(e)["states"])),
            ("warehouse", turn_both),
        ):
            with self.assertRaisesRegex(ValueError, "do not follow from each other"):
                acceptance.validate_evidence(self.changed(lambda e: edit(e, name, change)))

    def test_a_changed_type_an_unknown_field_and_an_unused_row_are_rejected(self):
        """For Python, 1 equals true and 1.0, and a page would show the difference."""
        def seen(change):
            def edit(evidence):
                run = evidence["stories"][0]
                for step in run["datasets"]["seen"]:
                    change(step)
                self.reseal(run)
            return edit

        for name, change in {
            "true for release 1": seen(lambda step: step.update(release=step["release"] == 1 or step["release"])),
            "false for status 0": seen(lambda step: step.update(status=step["status"] or False)),
            "2.0 for window 2": seen(lambda step: step.update(window=step["window"] and float(step["window"]))),
            "1 for a chosen fault": lambda e: e["stories"][0]["request"].update(crash=1),
            "true for version 1": lambda e: e["stories"][0]["attempt"]["manifest"].update(manifest_version=True),
            "0 for a fault that nobody chose": lambda e: e["maps"][0]["attempt"]["manifest"][
                "parameters"].update(crash=0),
            "1 for a removed container": lambda e: e["maps"][0]["attempt"]["cleanup"].update(container_removed=1),
            "a note at the top": lambda e: e.update(note="x"),
            "a verdict in a run": lambda e: e["stories"][0].update(verdict="failed"),
            "a verdict in the run of the warehouse": lambda e: e["warehouse"][0].update(verdict="failed"),
            "a verdict in an attempt": lambda e: e["stories"][0]["attempt"].update(verdict="failed"),
            "a name of the host": lambda e: e["host"].update(name="x"),
            "words instead of a time": lambda e: e.update(generated_utc="yesterday"),
        }.items():
            with self.subTest(change=name), self.assertRaises(ValueError):
                acceptance.validate_evidence(self.changed(change))
        self.evidence["rows"].append({"note": "x"})
        with self.assertRaisesRegex(ValueError, "no run refers to"):
            acceptance.validate_evidence(acceptance.sealed(self.evidence))

    def test_another_command_or_phase_in_a_long_story_is_rejected(self):
        def renamed(name, **facts):
            """Rename the only command of a phase, or the phase itself, in each row about it."""
            def edit(evidence):
                run = evidence[name][0]
                number = next(step["step"] for step in run["datasets"]["seen"] if step["phase"] == "window_1_prepared")
                for row in [*run["datasets"]["seen"], *run["datasets"]["timeline"]]:
                    if row["step"] == number:
                        row.update({name: value for name, value in facts.items() if name in row})
                self.reseal(run)
            return edit

        def added(evidence):
            run = evidence["damages"][0]
            seen, timeline = run["datasets"]["seen"], run["datasets"]["timeline"]
            step = {**seen[-1], "step": len(seen) + 1, "phase": "cleaning"}
            seen.append(step)
            timeline += [{"step": step["step"], "phase": "cleaning", "actor": "supervisor", "event": event,
                          "command": step["command"], **facts}
                         for event, facts in (("started", {}), ("ended", {"status": 0}))]
            self.reseal(run)

        for name, change in {"another command": renamed("damages", command="erase"),
                             "another phase": renamed("retries", phase="window_1"), "one more phase": added}.items():
            with self.subTest(change=name), self.assertRaisesRegex(ValueError, "other phases or commands"):
                acceptance.validate_evidence(self.changed(change))

    def test_recorded_digests_follow_from_the_recorded_rows(self):
        """Compute the digests in another place, for each content that a pointer names and nobody has changed."""
        run = acceptance.unpack(self.evidence)["stories"][0]["datasets"]
        text = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"))
        contents, compared = contents_of(run), 0
        for step in run["seen"]:
            bodies = {name: "".join(text(row) + "\n" for row in rows).encode()
                      for name, rows in contents[step["content"]].items()}
            files = {name: sha256(body).hexdigest() for name, body in bodies.items()}
            self.assertEqual(step["files"], files)
            self.assertEqual(step["lines"], {name: len(rows) for name, rows in contents[step["content"]].items()})
            self.assertEqual(step["content"], sha256(json.dumps(files, sort_keys=True).encode()).hexdigest())
            if step["digest"]:
                manifest = {"window": step["window"], "files": {f"{name}.jsonl": {
                    "sha256": files[name], "rows": step["lines"][name]} for name in files}}
                self.assertEqual(step["digest"], sha256(text(manifest).encode()).hexdigest())
                pointer = {name: step[name] for name in ("release", "window", "digest", "previous", "withdrew")}
                self.assertEqual(step["seal"], sha256(text(pointer).encode()).hexdigest())
                compared += 1
        self.assertGreater(compared, 5)

    def test_a_pointer_that_does_not_fit_is_a_wrong_step(self):
        def judged(change=lambda seen, step: None):
            datasets = acceptance.unpack(self.evidence)["stories"][0]["datasets"]
            seen = datasets["seen"]
            change(seen, lambda phase: next(step for step in reversed(seen) if step["phase"] == phase))
            self.assertLessEqual({*judge(seen, contents_of(datasets))}, {NOTHING, WINDOW_1, WINDOW_2})
            summary = ReleaseLab(Path(self.enterContext(tempfile.TemporaryDirectory()))).summary({}, datasets)
            wrong = {step["step"]: step["misfit"] for step in summary["steps"] if step["misfit"]}
            self.assertEqual(summary["wrong_steps"], [*wrong])
            return [(seen[number - 1]["phase"], reason) for number, reason in wrong.items()], summary["restored"]

        def same(seen, step, phase, other):
            """Let a step show everything that another one shows."""
            step(phase).update({name: value for name, value in step(other).items()
                                if name not in ("step", "phase", "command", "status")})

        self.assertEqual(judged(), ([], True))
        for name, change, phase, reason in (
            ("another window", lambda seen, step: step("restore_again").update(window=2), "restore_again", "window"),
            ("another artifact", lambda seen, step: step("restore_again").update(digest="0" * 64),
             "restore_again", "manifest"),
            ("an artifact without its manifest", lambda seen, step: step("window_2").update(manifest=None),
             "window_2", "manifest"),
            ("a refusal beside a lost manifest", lambda seen, step: step("window_2_early").update(manifest=None),
             "window_2_early", "manifest"),
            ("another release", lambda seen, step: step("restore").update(release=9), "restore", "order"),
            ("a restore that names no previous release", lambda seen, step: step("restore").update(previous=None),
             "restore", "order"),
            ("a restore that did nothing", lambda seen, step: same(seen, step, "restore", "window_2"),
             "restore", "order"),
            ("a repeat that released again", lambda seen, step: step("window_2_again").update(release=3),
             "window_2_again", "order"),
            ("window 1 in the place of window 2", lambda seen, step: same(seen, step, "window_2", "window_1"),
             "window_2", "order"),
            ("a prepared window that moved the pointer", lambda seen, step: seen[2].update(release=2),
             "window_1_again", "order"),
        ):
            with self.subTest(change=name):
                found, restored = judged(change)
                self.assertIn((phase, reason), found)
                self.assertFalse(restored and phase.startswith("restore"))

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
