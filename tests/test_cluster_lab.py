"""Check the cluster exercise and its parts: the project, the lab, the runner, the machine, the source, the judge and the evidence.

No test needs Docker. Stories play in a pretended cluster, and the machine talks to a scripted client. See cluster_support.py.
"""

import base64
import contextlib
import http.client
import io
import itertools
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import types
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from cluster import acceptance, desk, lab, machine, paper, runner, story
from cluster.judge import judge
from cluster.lab import BELONGS, CHOICES, SAFE, ClusterLab, project_files, told
from cluster.machine import Broken, Machine
from tests.cluster_support import (
    ENVIRONMENTS, EVIDENCE, LocalCase, PretendedMachine, ScriptedDocker, a_key, evidence, pretended, raising, recorded, rights_in, stopped_after,
    story_of,
)
from tests.workspace_support import ROOT, complete, guest, wait_for
from workspace_runner import container, runs
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import canonical, digest, rows_digest
from workspace_runner.store import Busy, Workspace

STORIES = [*acceptance.PLAN["stories"], {"incident": "day"}]
REQUEST = {"project": "rewards-cluster", "cancel_after_rows": 0, "incident": "state", **SAFE}
DELIVERIES = project_files()["input/deliveries.jsonl"].decode()


def named(request):
    return acceptance.named(request)


class ProjectTest(unittest.TestCase):
    def setUp(self):
        self.files = project_files()

    def test_the_defaults_are_the_safe_ones(self):
        self.assertEqual(json.loads(self.files["parameters.json"]), {"seed": 42, "incident": "state", **SAFE})
        self.assertEqual({*CHOICES}, {"incident", *SAFE})
        for name, safe in SAFE.items():
            self.assertIn(safe, CHOICES[name])

    def test_every_choice_has_a_story_and_an_end(self):
        self.assertEqual({*BELONGS} - {"day"}, {*CHOICES["incident"]})
        self.assertEqual({name for names in BELONGS.values() for name in names}, {*SAFE})
        for incident in CHOICES["incident"]:
            self.assertEqual({*acceptance.ENDS[incident]}, {*itertools.product(*(CHOICES[name] for name in BELONGS[incident]))})
        self.assertEqual(len({canonical(request) for request in STORIES}), 22)

    def test_every_design_file_exists_and_is_used(self):
        there = {name for name in self.files if name.startswith("designs/")}
        choices = json.loads(self.files["choices.json"])
        used = {design for decision in ("state", "rights") for designs in choices[decision].values() for design in designs.values()}
        used |= set(re.findall(r'designs/[\w./]+', Path(story.__file__).read_text()))  # The new computer gets its file from the director.
        self.assertEqual(there, used - {"designs/"})
        for decision in ("state", "rights"):
            self.assertEqual(choices[decision][SAFE[decision]], {})  # The safe design is the project as it lies there.

    def test_both_environments_differ_only_in_their_name(self):
        text = {name: self.files[f"environments/{name}/main.tf"].decode() for name in ENVIRONMENTS}
        self.assertNotEqual(text["production"], text["staging"])
        self.assertEqual(text["production"].replace("production", "staging"), text["staging"])

    def test_the_project_the_tools_and_the_check_name_the_same_versions(self):
        tools = ROOT / "cluster/images/tools"
        recipe, wanted = (tools / "Dockerfile").read_text(), (tools / "versions.tf").read_text()
        self.assertIn(f"hashicorp/terraform:{acceptance.VERSIONS['terraform']}@sha256:", recipe)
        self.assertIn(f"FROM {machine.WORKER}\n", recipe)
        self.assertIn(f'version     = "{acceptance.VERSIONS["provider"]}"', runner.LOCK.decode())
        for text in (wanted, *(body.decode() for name, body in self.files.items() if name.endswith("main.tf") and b"version = " in body)):
            self.assertIn(f'version = "{acceptance.VERSIONS["provider"]}"', text)
        self.assertIn("rancher/mirrored-pause:3.6", machine.START)
        self.assertTrue(all("@sha256:" in image for image in (machine.NODE, *machine.IMAGES.values())))

    def test_the_rights_of_the_project_are_those_of_the_check(self):
        self.assertEqual(rights_in(self.files["platform/main.tf"].decode()),
                         {kind: {(resource, verb) for resource, verbs in rights.items() for verb in verbs} for kind, rights in acceptance.RIGHTS.items()})

    def test_the_thief_and_the_paper_name_the_same_doors(self):
        thief = {"__name__": "thief"}
        with patch("sys.argv", ["thief.py", "an image"]):
            exec(self.files["thief.py"], thief)
        self.assertEqual(tuple(name for name, *_ in thief["DOORS"]), paper.THIEF)
        names = [name for own, other in (ENVIRONMENTS, ENVIRONMENTS[::-1]) for name, *_ in story.doors(own, other)] + [*story.greedy_pods()]
        self.assertEqual((len(names), len(set(names))), (34, 34))

    def test_doors_that_would_change_something_are_a_rehearsal(self):
        for own, other in (ENVIRONMENTS, ENVIRONMENTS[::-1]):
            for name, method, path, *_ in story.doors(own, other):
                self.assertEqual(method != "GET", path.endswith("?dryRun=All"), name)


class KeyTest(unittest.TestCase):
    """A worker that needs no key must not hold one, whoever has given it. Both the director and the thief look for it."""

    def setUp(self):
        self.key = a_key()

    def holds(self, text, status=200):
        api = lambda method, path, token=None: {"status": status if token == self.key else 401}
        return story.Story.holds_a_key(types.SimpleNamespace(machine=types.SimpleNamespace(api=api)), text)

    def test_the_director_finds_a_key_in_whatever_a_worker_gets(self):
        once = base64.b64encode(self.key.encode()).decode()
        private = "\n".join(("-----BEGIN EC PRIVATE KEY-----", secrets.token_hex(32), "-----END EC PRIVATE KEY-----"))
        certificate = base64.b64encode(("-----BEGIN CERTIFICATE-----\n" + "x" * 50).encode()).decode()
        config = f"users:\n- user:\n    client-certificate-data: {certificate}\n    client-key-data: {base64.b64encode(private.encode()).decode()}\n"
        for name, text in {
                "a variable": f"PATH=/bin\nKEY={self.key}\nHOME=/", "a file without an end of its line": "print(1)\n" + self.key, "a word of its command": f"login\n--token={self.key}",
                "a token in base64": f"KEY={once}", "base64 in several lines": "KEY:\n" + base64.encodebytes(self.key.encode()).decode(),
                "base64 for an address": "KEY=" + base64.urlsafe_b64encode(f"~~~???{self.key}".encode()).decode(), "a token that is packed twice": base64.b64encode(once.encode()).decode(),
                "a word before the base64": "KEY=deployer-" + once, "an address with base64": "https://vault.example/keys/" + once,
                "base64 in lines after a long word": "x" * 65 + "\n" + base64.encodebytes(self.key.encode()).decode(),
                "base64 in full lines before a word": base64.encodebytes(self.key.encode().ljust(171, b"\n")).decode() + "print",
                "a private key in JSON": json.dumps({"private_key": private}), "a private key in JSON in base64": base64.b64encode(json.dumps({"private_key": private}).encode()).decode(),
                "a private key in one line": private.replace("\n", ""), "a private key": private, "a file of keys": config, "a file of keys in base64": base64.encodebytes(config.encode()).decode()}.items():
            with self.subTest(name):
                self.assertTrue(self.holds(f"PASSWORD={secrets.token_hex(12)}\n{text}\n"))

    def test_a_password_a_digest_or_a_key_of_another_place_is_no_key_to_this_cluster(self):
        for text in (f"PASSWORD={secrets.token_hex(12)}", f"DIGEST=sha256:{'ab' * 32}", "print('eyJ')", a_key(), "-----BEGIN CERTIFICATE-----\n" + "x" * 64, "A" * 41, "A" * 42 + "===",
                     "looks for -----BEGIN PRIVATE KEY----- in each file"):
            self.assertFalse(self.holds(text + "\n"), text)

    def test_an_api_that_does_not_know_what_to_say_says_nothing_about_a_key(self):
        for status in (0, 429, 500, 503):
            with self.subTest(status=status), self.assertRaisesRegex(Broken, f"did not say .* status {status}"):
                self.holds(self.key, status)
        self.assertTrue(self.holds(self.key, 403))  # It knows who asks.

    def collect(self, sh, **pod):
        director = types.SimpleNamespace(machine=types.SimpleNamespace(sh=sh), containers={})
        return story.Story.handed_over(director, {"pod": {"metadata": {"annotations": {"note": "a\nb"}}, **pod}, "containers": [f"containerd://{letter * 64}" for letter in "ab"]})

    def test_what_a_pod_gets_comes_from_the_cluster_the_runtime_and_the_files(self):
        def sh(script, check=True):
            if script.startswith("crictl inspect"):
                return "".join(json.dumps({"info": {"config": {"envs": [{"key": "NAME", "value": f"of {name[0]}"}]}}, "status": {"mounts": [{"hostPath": f"/the disk/{name[0]}"}]}})
                               + f"\n{mark}\n" for _, _, name, _, _, mark in map(str.split, script.splitlines()))
            self.assertEqual(shlex.split(script.splitlines()[-2])[:2], ["show", "/the disk/b"])
            return "the files"

        text = self.collect(sh)
        for part in ("a\nb", "of a", "of b", "the files"):
            self.assertIn(part, text)

    def test_whoever_cannot_look_does_not_say_that_there_is_no_key(self):
        """A container that ends at this moment, a file that nobody can read, a folder that nobody can search, a client that fails."""
        about = json.dumps({"status": {"mounts": [{"hostPath": "/disk"}]}})
        inspect = lambda script, times: "".join(f"{about}\n{line.split()[-1]}\n" for line in script.splitlines()[:times])
        for name, known, files in (("one container", 1, "x"), ("no container", 0, "x"), ("a file", 2, None), ("the client", 2, "")):
            with self.subTest(name):
                self.assertIsNone(self.collect(lambda script, check=True: inspect(script, known) if script.startswith("crictl") else (
                    shlex.split(script.splitlines()[-2])[2] if files is None else files)))

    @unittest.skipUnless(shutil.which("sh") and shutil.which("find"), "This needs the tools of Unix")
    def test_the_computer_says_which_file_it_could_not_read(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "a folder/..2027").mkdir(parents=True)
        (root / "a folder/..2027/token").write_text("one")
        (root / "a folder/token").symlink_to("..2027/token")
        (root / "file").write_text("two")
        show = lambda *places: subprocess.run(["sh", "-c", story.SHOW + "".join(f"show {shlex.quote(str(place))} MARK\n" for place in places) + "echo\n"],
                                              capture_output=True, text=True, check=True).stdout
        self.assertEqual(show(root / "a folder", root / "file"), "one\ntwo\n\n")
        (root / "link").symlink_to("a folder")
        self.assertEqual(show(root / "link"), "one\n\n")  # The place of a mount may be a link.
        self.assertIn("MARK", show(root / "gone"))
        if os.getuid():  # Nothing is closed to root.
            (root / "file").chmod(0)
            self.assertEqual(show(root / "a folder", root / "file"), "one\nMARK\n\n")

    def test_the_thief_looks_into_the_variables_and_into_every_mounted_file(self):
        thief, root = {"__name__": "thief"}, Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch("sys.argv", ["thief.py", "an image"]):
            exec(lab.project_files()["thief.py"], thief)
        (root / "account/..2027").mkdir(parents=True)  # Kubernetes changes a whole folder at once by means of such links.
        (root / "account/..2027/token").write_text(self.key)
        (root / "account/..data").symlink_to("..2027")
        (root / "account/token").symlink_to("..data/token")
        for folder in ("a folder", "closed"):  # Nothing in Linux itself is a secret of the project.
            (root / folder).mkdir()
            (root / folder / "key").write_text(self.key)
        (root / "ledger").mkdir()
        (root / "ledger/A.json").write_text('{"event_id": "A"}')
        (root / "one").write_text(self.key + "\n")
        (root / "hosts").write_text("127.0.0.1 localhost")

        def finds(*places, **variables):
            mounts = root / "mounts"
            mounts.write_text(f"proc {root}/closed proc rw 0 0\n" + "".join(f"disk {place} ext4 rw 0 0\n".replace("a folder", "a\\040folder") for place in ("/", *places)))
            return thief["find_keys"](variables, mounts)

        self.assertEqual([finds(root / "account"), finds(root / "a folder"), finds(root / "ledger", root / "one"), finds(root / "hosts", KEY=f"Bearer {self.key}")], [[self.key]] * 4)
        self.assertEqual(finds(root / "ledger", root / "hosts", root / "gone", PASSWORD="0123456789abcdef"), [])
        # With several of them, the thief takes the one that this cluster knows. Without one, the API has to ask who is there.
        foreign, tried = a_key(), []

        def knock(method, path, body=None, key=None):
            tried.append((path, key))
            return 200 if key == self.key else 401

        for keys, mine in (([foreign, self.key], self.key), ([foreign], None), ([], None)):
            tried.clear()
            with patch.dict(thief, {"find_keys": lambda keys=keys: keys, "knock": knock}), contextlib.redirect_stdout(io.StringIO()) as out:
                thief["main"]()
            rows = [json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual([(row["door"], row["key"]) for row in rows], [(door, mine is not None) for door in paper.THIEF])
            self.assertEqual({key for path, key in tried if path != "/api"}, {mine})


class LabCase(LocalCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.lab = ClusterLab(self.root)
        self.project = self.lab.workspace.project("rewards-cluster")

    def playing(self, play=recorded):
        return patch("cluster.runner.run", play)

    def assert_nothing_is_left(self):
        self.assertEqual(list((self.project.path / "staging").iterdir()), [])
        self.assertEqual(self.lab.progress(), {"active": None})


class LabTest(LabCase):
    def test_only_the_decisions_of_an_incident_reach_its_story(self):
        unsafe = {"state": "one_state", "slip": True, "rights": "cluster_admin", "ledger": "container", "restart": "pod", "teardown": "by_hand"}
        for incident, own in BELONGS.items():
            kept = told({"project": "x", "incident": incident, **unsafe})
            self.assertEqual(kept, {"project": "x", "incident": incident, **SAFE, **{name: unsafe[name] for name in own}})

    def test_a_choice_runs_and_is_judged(self):
        with self.playing():
            view = self.lab.run({**REQUEST, "state": "one_state", "ledger": "container"})["project"]
        self.assertEqual((view["errors"], view["limits"], view["seed"]), ({}, runner.LIMITS, 42))
        self.assertEqual(view["parameters"], {"incident": "state", **SAFE, "state": "one_state"})  # The ledger belongs to another incident.
        summary = view["current"]["summary"]
        self.assertEqual((summary["found"], summary["right"], summary["points"]), ("lost", False, {"production": 0, "staging": 25}))
        self.assertEqual({name: summary["files"][name].encode() for name in project_files()}, self.project.files())
        self.assertEqual(self.lab.view()["projects"][0]["last"]["attempt"]["manifest"]["status"], "succeeded")
        self.assert_nothing_is_left()

    def test_a_request_with_a_wrong_field_type_or_value_starts_nothing(self):
        wrong = [{**REQUEST, **change} for change in (
            {"incident": "day"}, {"incident": "fire"}, {"incident": None}, {"incident": ["state"]}, {"state": "two_states"},
            {"state": None}, {"slip": 0}, {"slip": "false"}, {"incident": "theft", "rights": "all"}, {"incident": "restart", "ledger": 1}, {"incident": "restart", "restart": True},
            {"incident": "teardown", "teardown": "destroy "}, {"cancel_after_rows": 1}, {"cancel_after_rows": "0"},
            {"project": "rewards-a"}, {"project": None}, {"project": "../rewards-cluster"}, {"seed": 42})]
        wrong += [{name: value for name, value in REQUEST.items() if name != missing} for missing in REQUEST]
        wrong += [{}, [], None, "state"]
        before = self.project.files()
        with self.playing(lambda *_: self.fail("A cluster has started.")):
            for request in wrong:
                with self.subTest(request=request), self.assertRaises(ValueError):
                    self.lab.run(request)
        self.assertEqual((self.project.runs(), self.project.files()), ([], before))
        self.assert_nothing_is_left()

    def test_a_wrong_value_of_another_incident_is_refused_as_well(self):
        """The page sends all decisions. A value that is in no list is a mistake of the sender, whatever the incident is."""
        with self.playing(lambda *_: self.fail("A cluster has started.")):
            for change in ({"rights": None}, {"ledger": "tape"}, {"restart": True}, {"teardown": "destroy "}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    self.lab.run({**REQUEST, **change})

    def test_every_run_looks_for_dead_clusters_of_others(self):
        with self.playing(), patch("cluster.lab.bury") as buried:
            self.lab.run(REQUEST)
            self.assertEqual(buried.call_count, 1)
            buried.side_effect = Broken("Docker does not answer.")
            self.lab.run(REQUEST)  # That is no reason to refuse a run.

    def test_a_value_that_the_user_has_stored_by_hand_can_run(self):
        project, asked = self.lab._project("rewards-cluster"), []
        project.write("parameters.json", parameters_file(**{**json.loads(project.files()["parameters.json"]), "incident": "restart", "ledger": "mine"}))
        with self.playing(lambda store_id, run_id, payload, *_: asked.append(json.loads(payload)["parameters"]["ledger"]) or container.Outcome("exited", 1)):
            self.lab.run({**REQUEST, "incident": "restart", "ledger": "mine"})
            self.assertEqual(asked, ["mine"])
            with self.assertRaises(ValueError):
                self.lab.run({**REQUEST, "incident": "restart", "ledger": "yours"})

    def test_a_value_of_another_incident_does_not_matter(self):
        with self.playing():
            view = self.lab.run({**REQUEST, "incident": "theft", "ledger": "container"})["project"]
        self.assertEqual((view["parameters"]["ledger"], view["current"]["summary"]["found"]), ("volume", "nothing"))

    def test_an_end_without_a_result_keeps_the_last_one(self):
        with self.playing():
            good = self.lab.run(REQUEST)["project"]["current"]
        for outcome, status in ((container.Outcome("cancelled"), "cancelled"), (container.Outcome("timed_out"), "timed_out"),
                                (container.Outcome("exited", 1, log="Error: no disk\n"), "failed")):
            with self.subTest(status=status), self.playing(guest([], outcome)):
                view = self.lab.run({**REQUEST, "incident": "restart"})["project"]
                self.assertEqual((view["runs"][0]["manifest"]["status"], view["last"]["attempt"]["log"]), (status, outcome.log))
                self.assertEqual(view["current"], good)
                self.assert_nothing_is_left()
        self.assertEqual([one["manifest"]["status"] for one in self.project.runs()], ["failed", "timed_out", "cancelled", "succeeded"])

    def test_a_second_run_waits_for_nobody_and_a_cancelled_one_ends(self):
        started = threading.Event()

        def endless(store_id, run_id, payload, limits, cancel, on_line):
            started.set()
            wait_for(cancel.is_set)
            return container.Outcome("cancelled")

        with self.playing(endless):
            first = {}
            worker = threading.Thread(target=lambda: first.update(self.lab.run(REQUEST)), daemon=True)
            worker.start()
            self.assertTrue(started.wait(20))
            self.assertEqual(self.lab.progress()["active"], {"project": "rewards-cluster", "progress": None})
            with self.assertRaisesRegex(Busy, "Wait for the active run"):
                self.lab.run(REQUEST)
            self.assertEqual(self.lab.cancel(), {"cancelled": True})
            worker.join(20)
        self.assertEqual([one["manifest"]["status"] for one in first["project"]["runs"]], ["cancelled"])
        self.assertEqual(self.lab.cancel(), {"cancelled": False})
        self.lab.close()
        with self.assertRaisesRegex(Busy, "stopping"):
            self.lab.run(REQUEST)

    def test_a_project_that_publishes_something_else_has_no_verdict(self):
        with self.playing(guest(complete(rows=[{"team": 1}]))):
            view = self.lab.run(REQUEST)["project"]
        self.assertIsNone(view["current"]["summary"])
        self.assertEqual(view["errors"], {})

    def test_what_a_killed_process_has_left_is_removed_with_its_networks(self):
        """The recovery of the other exercises knows only containers. This one must ask for the whole cluster."""
        def killed(store_id, run_id, *_):
            asked.append((store_id, run_id))
            raise KeyboardInterrupt

        asked, swept = [], []
        for recover in (lambda: self.lab.recover(), lambda: self.lab.run(REQUEST)):
            with self.playing(killed), patch("workspace_runner.container.remove", lambda *_: None), self.assertRaises(KeyboardInterrupt):
                self.lab.run(REQUEST)  # Docker could not confirm the removal.
            with self.playing(), patch("cluster.runner.sweep", lambda *request: swept.append(request) or request[1]):
                recover()
            store, run_id = asked[-1]
            self.assertEqual(swept[-1], (store, {run_id}))
            self.assertEqual(self.project.unconfirmed(), [])


    def test_a_network_that_docker_could_not_remove_is_not_forgotten(self):
        """The container goes and the network stays, because Docker refuses once. A later run has to remove it."""
        docker = ScriptedDocker(self)

        def killed(store_id, run_id, *_):
            docker.put("network", f"studio-cluster-{run_id}", studio_workspace_store=store_id, studio_workspace_run=run_id)
            raise KeyboardInterrupt

        self.enterContext(patch("cluster.runner.sweep", machine.sweep))
        self.enterContext(patch("workspace_runner.store.LATE_SECONDS", -1))  # Do not wait a minute for a client that may still work.
        with self.playing(killed), patch("workspace_runner.container.remove", lambda *_: None), self.assertRaises(KeyboardInterrupt):
            self.lab.run(REQUEST)
        docker.plan(fail=[{"when": ["network rm"], "say": "network has active endpoints"}])
        with self.playing(), contextlib.suppress(Busy, ValueError):  # This run may refuse to start.
            self.lab.run(REQUEST)
        docker.plan()
        with self.playing():
            self.lab.run(REQUEST)
        self.assertEqual(docker.exists(), [])


class RunnerTest(LabCase):
    """Run the real runner and the real director. Only the cluster is pretended."""

    def attempt(self, request=REQUEST, **options):
        parameters = {**SAFE, **{name: value for name, value in request.items() if name in CHOICES}}
        self.project.write("parameters.json", json.dumps({"seed": 42, **parameters}).encode())
        attempt = runs.execute(self.project, runner=runner.run, **options)
        self.assert_nothing_is_left()
        return attempt

    def test_every_story_shows_the_recorded_rows(self):
        """This tells the pretended cluster from a wrong one, and a changed director from the one that has played the recorded stories."""
        with pretended() as opened:
            for request in STORIES:
                with self.subTest(story=named(request)):
                    attempt = self.attempt(request)
                    self.assertEqual((attempt["manifest"]["status"], attempt["reason"]), ("succeeded", None), attempt["log"])
                    found, wanted = self.project.snapshot()[2], story_of(request)["datasets"]
                    for one in (found, wanted):
                        for row in one.get("rest", []):
                            row.pop("objects_before")  # A real cluster has many more objects of its own.
                        one["cluster"][0].pop("tools")
                    self.assertEqual(found, wanted)
        self.assertEqual(len(opened), len(STORIES))
        self.assertTrue(all(one.closed for one in opened))

    def test_a_slow_computer_publishes_the_same_rows(self):
        """Terraform saves its state again while a long command runs. The README promises the same digest for the same choices."""
        found = []
        for saves in (1, 2):
            with pretended(saves=saves):
                found.append(self.attempt()["manifest"]["output"]["digest"])
        self.assertEqual(*found)

    def test_objects_that_a_young_cluster_makes_late_are_not_left_behind(self):
        """The cluster still fills its own rooms after it has said that it is ready."""
        late = [("ConfigMap", "default", "kube-root-ca.crt"), ("ServiceAccount", "default", "default")]
        with pretended(late=late):
            self.attempt({"incident": "day"})
        rest = self.project.snapshot()[2]["rest"][0]
        self.assertEqual((rest["missing"], rest["new"]), ([], []))

    def test_no_password_or_token_gets_into_the_rows_or_the_log(self):
        with pretended() as opened:
            for request in ({"incident": "day"}, {"incident": "state", "state": "one_state"}, {"incident": "theft", "rights": "cluster_admin"}):
                log = self.attempt(request)["log"]
                self.assertIn("$ cd ", log)
                words = [*opened[-1].keys, *(question["password"] for do, question in opened[-1].asked if "password" in question), *opened[-1].admin.values()]
                self.assertGreater(len(words), 5)
                published = canonical(self.project.snapshot()[2]) + log
                for word in (*words, opened[-1].desk_address):
                    self.assertNotIn(word, published)

    def test_a_password_that_a_changed_project_prints_is_covered(self):
        """Terraform may name it in an error, and a project may even make a name of it. It must reach neither the rows nor the log."""
        with pretended() as opened, patch("cluster.story.brief", lambda said: f"Error: {opened[-1].sources['staging']['password']}!" if opened[-1].sources else said):
            attempt = self.attempt()
            password = opened[-1].sources["staging"]["password"]
        published = canonical(self.project.snapshot()[2]) + attempt["log"]
        self.assertEqual(attempt["manifest"]["status"], "succeeded", attempt["log"])
        self.assertNotIn(password, published)
        self.assertIn("Error: (secret)!", published)

    def test_a_password_in_base64_is_covered_as_well(self):
        """Kubernetes shows each secret in this form, so an error can name it without any wish to hide it."""
        forms = lambda word: [base64.b64encode(text.encode()).decode() for text in (word, word + "\n", f"x:{word}", base64.b64encode(word.encode()).decode())]
        with pretended() as opened, patch("cluster.story.brief", lambda said: "Error: " + " ".join(forms(opened[-1].sources["staging"]["password"])) if opened[-1].sources else said):
            attempt = self.attempt()
        published = canonical(self.project.snapshot()[2]) + attempt["log"]
        self.assertEqual(attempt["manifest"]["status"], "succeeded", attempt["log"])
        for form in forms(opened[-1].sources["staging"]["password"]):
            self.assertNotIn(form.rstrip("=")[:30], published)

    def test_a_password_that_is_cut_in_two_is_covered_as_well(self):
        """The rows keep only the beginning of a long error, so the password has to go before somebody cuts the sentence."""
        def error():
            _, question = opened[-1].asked[-1]
            if question["folder"].endswith("production") and question["arguments"][0] == "apply":
                return {"code": 1, "out": "Error: " + "x" * 385 + opened[-1].sources["production"]["password"]}
            return None

        with pretended(broken={"terraform": error}) as opened:
            attempt = self.attempt()
        password = opened[-1].sources["production"]["password"]
        said = next(row["said"] for row in self.project.snapshot()[2]["steps"] if row["status"] == 1)
        self.assertEqual(attempt["manifest"]["status"], "succeeded", attempt["log"])
        self.assertNotIn(password[:5], said)

    def test_a_key_that_the_project_hands_over_is_shown_but_never_published(self):
        """Production gets it, in a helper beside its worker, so no thief can find it. The project also prints it, together with a key that nobody has given to a worker."""
        key, other, helper, real = a_key(), a_key(), "f" * 64, PretendedMachine.given

        def given(self, environment):
            self.keys[key] = ("rewards-production", "worker")
            return real(self, environment) | ({helper: ({"KEY": key}, {})} if environment == "production" else {})

        printed = lambda machine: f"Error: {key} {other} {machine.admin['key']} {base64.b64encode(f'key: {key}'.encode()).decode()}"
        with pretended() as opened, patch.object(PretendedMachine, "given", given), patch("cluster.story.brief", lambda text: printed(opened[-1])):
            attempt = self.attempt()
        rows = self.project.snapshot()[2]
        self.assertEqual(attempt["manifest"]["status"], "succeeded", attempt["log"])
        self.assertEqual({(row["environment"], row["worker"]["key"]) for row in rows["seen"] if row["worker"]}, {("production", True), ("staging", False)})
        self.assertTrue(all(row["said"] in (None, "Error: (secret) (secret) (secret) (secret)") for row in rows["steps"]), rows["steps"])
        for word in printed(opened[-1]).split()[1:]:
            self.assertNotIn(word, canonical(rows) + attempt["log"])

    def test_a_worker_has_to_ask_again_before_anybody_looks_at_its_ledger(self):
        """A container is ready before its program has begun. On a fast computer, a look came too early to see what the program does at its start."""
        with pretended() as opened, patch.object(PretendedMachine, "do_log_of", lambda self, name: {"left": len(self.sources[name]["waiting"]), "asked": 1}):
            attempt = self.attempt()
        self.assertEqual(attempt["manifest"]["status"], "failed")
        self.assertIn("A worker does not ask for its deliveries any more.", attempt["log"])

    def test_an_old_worker_that_still_runs_cannot_answer_for_the_new_one(self):
        """The cluster forgets a deleted pod before its program has ended."""
        real = PretendedMachine.sh
        slow = lambda self, script, **options: "1\n" if script.startswith("ls -d ") else real(self, script, **options)
        with pretended(), patch.object(PretendedMachine, "sh", slow):
            attempt = self.attempt({"incident": "restart", "restart": "pod"})
        self.assertEqual(attempt["manifest"]["status"], "failed")
        self.assertIn("The old worker did not end.", attempt["log"])

    def test_a_worker_that_nobody_can_look_into_ends_the_run(self):
        with pretended(), patch.object(story.Story, "handed_over", lambda *_: None):
            attempt = self.attempt()
        self.assertEqual(attempt["manifest"]["status"], "failed")
        self.assertIn("Nobody could read what the worker of production gets.", attempt["log"])

    def test_a_right_for_one_name_is_used_by_requests_for_this_name_only(self):
        who, rows = ("staging", "rewards-staging", "secrets"), {"rights": []}
        granted = {(*who, "get", "source"), (*who, "patch", "source"), (*who, "create", ""), (*who, "delete", "")}
        used = {(*who, "get", "source"), (*who, "patch", "other"), (*who, "create", ""), (*who, "delete", "source"), (*who, "delete", "other")}
        story.Story.write_rights(types.SimpleNamespace(rows=rows), granted, (used, {(*who, "watch", "source")}))
        found = {(row["verb"], row["name"]): (row["granted"], row["used"], row["refused"]) for row in rows["rights"]}
        self.assertEqual(found, {("get", "source"): (True, True, False), ("patch", "source"): (True, False, False), ("patch", ""): (False, True, False),
                                 ("create", ""): (True, True, False), ("delete", ""): (True, True, False), ("watch", ""): (False, False, True)})

    def test_a_binding_of_the_cluster_itself_that_gains_an_account_is_shown(self):
        real_open, real_change = PretendedMachine.open, PretendedMachine.change_platform

        def opened(self):
            self.add("ClusterRoleBinding", "", "cluster-admin")
            self.bind("ClusterRoleBinding", "", "cluster-admin", "ClusterRole", "cluster-admin", "kube-system", "nobody")
            return real_open(self)

        def changed(self, arguments):
            self.bindings["ClusterRoleBinding", "", "cluster-admin"]["subjects"].append({"kind": "ServiceAccount", "namespace": "rewards-staging", "name": "default"})
            return real_change(self, arguments)

        with pretended(), patch.object(PretendedMachine, "open", opened):
            self.assertEqual(self.attempt()["manifest"]["status"], "succeeded")
            before = self.project.snapshot()[2]["platform"][0]["bindings"]
            with patch.object(PretendedMachine, "change_platform", changed):
                self.attempt()
        self.assertEqual(set(self.project.snapshot()[2]["platform"][0]["bindings"]) - set(before), {
            "everywhere/cluster-admin: ClusterRole cluster-admin for ServiceAccount kube-system/nobody, ServiceAccount rewards-staging/default"})

    def test_every_request_that_was_refused_counts_except_those_of_the_director(self):
        worker = {"username": "system:serviceaccount:rewards-staging:worker"}
        events = [{"user": worker, "verb": "get", "userAgent": agent, "requestURI": "/metrics?x=1", "annotations": {"authorization.k8s.io/decision": decision}}
                  for agent, decision in (("studio-director", "forbid"), ("studio-director-7", "forbid"), ("curl", "allow"))]
        host = types.SimpleNamespace(agent="studio-director-7", sh=lambda *_, **__: "\n".join(map(json.dumps, events)))
        used, refused = story.Story.used(types.SimpleNamespace(machine=host, tokens={}, patience=1))
        self.assertEqual((used, refused), (set(), {("worker of staging", "", "/metrics", "get", "")}))

    def test_a_run_that_is_cancelled_before_its_start_opens_no_cluster(self):
        with pretended() as opened:
            cancel = runs.Cancellation()
            cancel.set()
            self.assertEqual(self.attempt(cancel=cancel)["manifest"]["status"], "cancelled")
            late = types.SimpleNamespace(is_set=lambda: True)
            self.assertEqual(runner.run("store", "run", json.dumps({"files": {}}), runner.LIMITS, late, self.fail).reason, "cancelled")
        self.assertEqual(opened, [])

    def test_a_run_that_is_cancelled_in_the_middle_removes_its_cluster(self):
        cancel, places = runs.Cancellation(), []

        def observe(progress):
            places.append(progress)
            if progress["staged_rows"] == 2:
                cancel.set()

        with pretended() as opened:
            attempt = self.attempt(cancel=cancel, observer=observe)
        self.assertEqual((attempt["manifest"]["status"], attempt["reason"], attempt["cleanup"]), ("cancelled", None, acceptance.TIDY))
        self.assertTrue(opened[0].closed)
        self.assertEqual((places[-1]["staged_rows"], self.project.current()), (2, None))

    def test_a_run_ends_at_its_deadline_wherever_it_is(self):
        for name, Stopping in (("while it waits for the desk", stopped_after(20, "timed_out")), ("by the clock", None)):
            now = itertools.count(0, 60)
            clock = patch.object(runner, "time", types.SimpleNamespace(monotonic=lambda: next(now)))
            with self.subTest(moment=name), pretended() as opened, (patch("cluster.runner.Machine", Stopping) if Stopping else clock):
                attempt = self.attempt()
                self.assertEqual((attempt["manifest"]["status"], attempt["reason"], attempt["cleanup"]), ("timed_out", None, acceptance.TIDY))
                self.assertTrue(all(one.closed for one in opened))

    def test_a_story_that_cannot_go_on_says_why_in_the_log(self):
        sentence, lost = "Error: Invalid value for variable", "The desk could not do it. ValueError: no"
        for name, broken, words in (
                ("Terraform", {"terraform": {"code": 1, "out": f"╷\n│ {sentence}\n│ \n│ The disk is no tape.\n╵"}},
                 f"terraform init failed. {sentence} The disk is no tape."),
                ("the source", {"open_source": raising(Broken(lost))}, lost),
                ("the worker", {"log_of": {"left": 4}}, "The workers did not come to rest.")):
            with self.subTest(stops=name), pretended(broken=broken) as opened:
                attempt = self.attempt()
                self.assertEqual((attempt["manifest"]["status"], attempt["reason"]), ("failed", "The program exited with status 1."))
                self.assertTrue(attempt["log"].rstrip().endswith(words), attempt["log"])
                self.assertIn("$ cd platform && terraform init", attempt["log"])
                self.assertTrue(opened[0].closed)

    def test_a_cluster_that_does_not_open_is_removed_as_well(self):
        with pretended(broken={"open": raising(Broken("The cluster did not get ready."))}) as opened:
            attempt = self.attempt()
        self.assertEqual((attempt["manifest"]["status"], attempt["log"].strip()), ("failed", "The cluster did not get ready."))
        self.assertTrue(opened[0].closed)

    def test_a_changed_project_that_lacks_a_part_says_which(self):
        for name, files, request, words in (
                ("no thief", {"thief.py": None}, {"incident": "theft"}, "KeyError: 'thief.py'"),
                ("no such design", {"choices.json": b'{"state": {}, "rights": {}}'}, REQUEST, "KeyError: 'own_state'"),
                ("a list of choices", {"choices.json": b"[]"}, REQUEST, "TypeError"),
                ("an unknown incident", {}, {"incident": "fire"}, "AttributeError")):
            with self.subTest(project=name), pretended() as opened:
                parameters = {"seed": 42, **SAFE, **{key: value for key, value in request.items() if key in CHOICES}}
                changed = {**project_files(), **files, "parameters.json": json.dumps(parameters).encode()}
                changed = {place: body for place, body in changed.items() if body is not None}
                project = Workspace(self.root / name.replace(" ", "-")).create("changed", changed, runner.LIMITS)
                attempt = runs.execute(project, runner=runner.run)
                self.assertEqual((attempt["manifest"]["status"], attempt["cleanup"]), ("failed", acceptance.TIDY))
                self.assertIn("The story cannot use the changed project.", attempt["log"])
                self.assertIn(words, attempt["log"])
                self.assertTrue(all(one.closed for one in opened))

    def test_too_much_output_ends_the_run_and_the_cluster(self):
        for limit, value in (("MAX_OUTPUT_ROWS", 3), ("MAX_OUTPUT_ROWS", 9), ("MAX_OUTPUT_BYTES", 2000)):  # During the story, and after it.
            with self.subTest(limit=limit, value=value), patch.object(runs, limit, value), pretended() as opened:
                attempt = self.attempt()
                self.assertEqual(attempt["manifest"]["status"], "failed")
                self.assertIn("A run may write at most", attempt["reason"])
                self.assertTrue(opened[0].closed)

    def test_the_log_keeps_its_end(self):
        with pretended(broken={"terraform": {"code": 1, "out": "x" * 20_000 + "\nError: the last words\n"}}):
            log = self.attempt()["log"]
        self.assertEqual(len(log), container.MAX_LOG)
        self.assertIn("the last words", log)

    def test_changed_limits_are_refused_before_anything_starts(self):
        for name, value in (("memory_mb", 96), ("cpu_percent", 100), ("pids", 32)):
            with self.subTest(limit=name), pretended() as opened:
                self.project.set_limits({**runner.LIMITS, name: value})
                attempt = self.attempt()
                self.assertEqual((attempt["manifest"]["status"], attempt["cleanup"], opened), ("failed", acceptance.TIDY, []))
                self.assertIn("Only timeout_seconds can change here", attempt["reason"])
        self.project.set_limits({**runner.LIMITS, "timeout_seconds": 60})
        with pretended() as opened:
            self.assertEqual(self.attempt()["manifest"]["status"], "succeeded")
        self.assertEqual({question["timeout"] for do, question in opened[0].asked if do == "terraform"}, {60})

    def test_a_run_never_claims_a_removal_that_docker_does_not_confirm(self):
        for part in ("containers", "networks", "volumes"):
            for broken in ({}, {"about": raising(Broken("no"))}):
                with self.subTest(left=part, broken=bool(broken)), pretended(left={part: 1}, broken=broken):
                    attempt = self.attempt()
                    self.assertIs(attempt["cleanup"]["container_removed"], False)
                    self.assertIn(attempt["manifest"]["run_id"], self.project.unconfirmed())  # The next run tries again.


class ImagesTest(LabCase):
    def test_a_missing_image_is_named_with_the_command_that_gets_it(self):
        docker = ScriptedDocker(self)
        for image, way in ((machine.TOOLS, "docker build --tag studio-cluster-tools:1 cluster/images/tools"),
                           *((image, f"docker pull {image}") for image in (machine.NODE, machine.PAUSE, machine.WORKER))):
            docker.plan(missing=[image])
            with self.subTest(image=image):
                attempt = runs.execute(self.project, runner=runner.run)
                self.assertEqual((attempt["manifest"]["status"], attempt["cleanup"]), ("failed", acceptance.TIDY))
                self.assertTrue(attempt["reason"].endswith(f"Get it with: {way}"), attempt["reason"])
        self.assertEqual((docker.calls("create"), docker.exists()), ([], []))
        docker.plan()
        self.assertEqual(runner.images(), "sha256:" + "4" * 64)

    def test_a_docker_on_another_computer_is_refused(self):
        docker = ScriptedDocker(self)
        with patch.dict("os.environ", {"DOCKER_HOST": "tcp://192.0.2.9:2375"}):
            attempt = runs.execute(self.project, runner=runner.run)
        self.assertEqual((attempt["reason"], docker.calls("create")), ("Select a local Unix-socket Docker engine.", []))


class MachineTest(unittest.TestCase):
    """Let the real machine talk to a scripted Docker client."""

    def setUp(self):
        self.enterContext(patch.object(machine, "TICK", 0.02))

    def neighbours(self, docker):
        """Things with other labels or other names. Nobody may touch them."""
        docker.put("container", "studio-cluster-run-2-node", studio_workspace_store="store", studio_workspace_run="run-2")
        docker.put("container", "studio-cluster-run-1-node", studio_workspace_store="another", studio_workspace_run="run-1")
        docker.put("container", "studio-workspace-run-1", studio_workspace_store="store", studio_workspace_run="run-1")
        docker.put("container", "studio-cluster-by-hand")
        docker.put("network", "studio-cluster-run-2", studio_workspace_store="store", studio_workspace_run="run-2")
        docker.put("network", "bridge")
        return docker.exists()

    def test_a_cluster_is_closed_to_the_outside_and_carries_its_labels(self):
        docker = ScriptedDocker(self)
        one = Machine("store", "run-7").open()
        self.assertEqual((one.desk_address, one.admin), ("192.0.2.3", {"ca": "ca", "cert": "cert", "key": "key"}))
        self.assertEqual(docker.exists("container"), ["studio-cluster-run-7-desk", "studio-cluster-run-7-node"])
        network, node, desk_call = docker.calls("network", "create")[0], *(next(
            call for call in docker.calls("create", "--name") if f"studio-cluster-run-7-{part}" in call) for part in ("node", "desk"))
        self.assertIn("--internal", network)
        for call in (network, node, desk_call):
            self.assertIn("studio.workspace.store=store", call)
            self.assertIn("studio.workspace.run=run-7", call)
            for word in call:
                self.assertNotRegex(word, r"^(-p|-P|-v|--publish.*|--volume.*|--mount.*|--expose.*|--pid|--ipc|--add-host.*)(=|$)")
                self.assertNotIn("docker.sock", word)
        for call in (node, desk_call):
            self.assertIn("--pull=never", call)
            self.assertEqual([call[place + 1] for place, word in enumerate(call) if word == "--network"], ["studio-cluster-run-7"])
            self.assertEqual(*(call[call.index(flag) + 1] for flag in ("--memory", "--memory-swap")))
        self.assertIn(machine.NODE, node)
        self.assertIn("LIFETIME=900", node)
        self.assertNotIn("--privileged", desk_call)
        self.assertLessEqual({"--read-only", "--cap-drop=ALL", "no-new-privileges=true", "65534:65534", machine.TOOLS}, {*desk_call})
        self.assertEqual(docker.sessions(), {True})  # A client in the session of the terminal would die with the first Ctrl+C.
        copied = json.loads((docker.state / "copied.json").read_text())
        self.assertEqual(copied, ["agent/images/studio.tar"])
        self.assertEqual(one.close(), {"containers": 0, "networks": 0, "volumes": 0, "volumes_before": 4})
        self.assertEqual(docker.exists(), [])

    def test_a_removal_takes_only_what_belongs_to_the_run(self):
        docker = ScriptedDocker(self)
        others = self.neighbours(docker)
        one = Machine("store", "run-10").open()
        self.assertEqual(len(docker.exists()), len(others) + 7)
        one.close()
        self.assertEqual(docker.exists(), others)

    def test_a_start_that_fails_half_way_leaves_nothing(self):
        docker = ScriptedDocker(self)
        others = self.neighbours(docker)
        steps = {"network": ["network create"], "node": ["create --name", "-node --hostname"], "images": ["save"], "copy": ["cp"], "start": ["start", "-node"],
                 "desk": ["create --name", "-desk --label"], "listen": ["--attach"], "address": ["IPAddress"]}
        for number, (name, words) in enumerate(steps.items(), 30):
            docker.plan(fail=[{"when": words, "say": "no space left on device"}])
            with self.subTest(step=name):
                outcome = runner.run("store", f"run-{number}", json.dumps({"files": {}, "parameters": SAFE}), runner.LIMITS, runs.Cancellation(), self.fail)
                self.assertEqual((outcome.reason, outcome.exit_code, outcome.removed), ("exited", 1, True))
                self.assertIn("The desk stopped working." if name == "listen" else "no space left on device", outcome.log)
                self.assertEqual(docker.exists(), others)

    def test_a_docker_that_does_not_answer_any_more_confirms_nothing(self):
        docker = ScriptedDocker(self, fail=[{"when": [], "say": "Cannot connect to the Docker daemon"}])
        with patch.object(runner, "images", lambda: "sha256:" + "4" * 64):
            outcome = runner.run("store", "run-29", json.dumps({"files": {}, "parameters": SAFE}), runner.LIMITS, runs.Cancellation(), self.fail)
        self.assertEqual((outcome.reason, outcome.removed, docker.exists()), ("exited", False, []))
        self.assertIn("Cannot connect to the Docker daemon", outcome.log)

    def test_a_part_that_stays_is_counted(self):
        docker = ScriptedDocker(self)
        for part, wanted in (("run-20-node", {"containers": 1}), ("run-20", {"containers": 2, "networks": 1})):
            with self.subTest(part=part):
                docker.plan(stay=[part])
                one = Machine("store", "run-20")
                docker.put("network", one.name, studio_workspace_store="store", studio_workspace_run="run-20")
                for name in (one.node, one.desk)[:wanted["containers"]]:
                    docker.put("container", name, studio_workspace_store="store", studio_workspace_run="run-20")
                self.assertEqual(one.close(), {"containers": 0, "networks": 0, "volumes": 0, "volumes_before": 0, **wanted})

    def test_a_disk_that_stays_is_counted(self):
        docker, real = ScriptedDocker(self), machine.docker
        one = Machine("store", "run-21").open()
        with patch.object(machine, "docker", lambda *words, **options: real(*(word for word in words if word != "--volumes"), **options)):
            self.assertEqual(one.close(), {"containers": 0, "networks": 0, "volumes": 4, "volumes_before": 4})
        self.assertEqual(docker.exists(), ["0", "1", "2", "3"])

    def test_a_removal_that_fails_once_is_tried_again(self):
        ScriptedDocker(self)
        real, failures = machine.docker, iter([True, False, True])

        def moody(*words, **options):
            if words[0] == "rm" and next(failures, False):
                raise Broken("docker rm failed: device or resource busy")
            return real(*words, **options)

        one = Machine("store", "run-22").open()
        with patch.object(machine, "docker", moody):
            self.assertEqual(one.close()["containers"], 0)

    def test_a_later_recovery_removes_the_clusters_of_these_runs_only(self):
        docker = ScriptedDocker(self)
        others = self.neighbours(docker)
        for number in (1, 3):
            for kind, name in (("container", f"studio-cluster-run-{number}{'-old' * (number == 1)}-node"), ("container", f"studio-cluster-run-{number}-desk"),
                               ("network", f"studio-cluster-run-{number}")):
                docker.put(kind, name, studio_workspace_store="store", studio_workspace_run=f"run-{number}")
        self.assertEqual(machine.sweep("store", {"run-1", "run-3", "run-99"}), {"run-1", "run-3"})
        self.assertEqual(docker.exists(), others)
        self.assertEqual(machine.sweep("store", {"run-1", "run-3"}), set())
        self.assertTrue(all("--volumes" in call for call in docker.calls("rm") if call[0] == "rm"))
        self.assertEqual(machine.sweep("store"), {"run-2"})  # Without a list, every cluster of this workspace goes.
        docker.put("network", "studio-cluster-run-5", studio_workspace_store="store", studio_workspace_run="run-5")
        for words in (["network ls"], ["network rm"]):
            docker.plan(fail=[{"when": words, "say": "Cannot connect to the Docker daemon"}])
            self.assertIsNone(machine.sweep("store", {"run-5"}))

    def test_a_cluster_that_is_older_than_it_can_live_is_buried_whoever_made_it(self):
        """The host of the check can be killed, and its workspace is gone then. Nobody else would look for such a cluster."""
        docker = ScriptedDocker(self)
        others, now = self.neighbours(docker), int(time.time())
        for name, began in (("old", now - machine.LIFETIME - 120), ("young", now - machine.LIFETIME)):
            for kind, part in (("container", "-node"), ("container", "-desk"), ("network", "")):
                docker.put(kind, f"studio-cluster-{name}{part}", studio_cluster_began=str(began))
        docker.put("container", "studio-cluster-asleep-node", studio_cluster_began=str(now - 99999), status="running")  # The laptop slept in the middle of a story.
        machine.bury()
        self.assertEqual(docker.exists(), sorted([*others, "studio-cluster-asleep-node", *(f"studio-cluster-young{part}" for part in ("", "-desk", "-node"))]))
        self.assertTrue(all("--volumes" in call for call in docker.calls("rm") if call[0] == "rm"))

    def test_a_dead_cluster_that_somebody_else_removes_stops_nobody(self):
        docker = ScriptedDocker(self, fail=[{"when": ["rm --volumes"], "say": "removal of container is already in progress"}])
        docker.put("container", "studio-cluster-old-node", studio_cluster_began="1")
        machine.bury()

    def test_a_cluster_that_does_not_start_says_why(self):
        ScriptedDocker(self)
        said = types.SimpleNamespace(stdout="level=fatal msg=\"no space left on device\"\n")
        with patch.object(Machine, "start_talking", side_effect=Broken("The cluster did not get ready.")), patch("cluster.machine.subprocess.run", return_value=said):
            with self.assertRaisesRegex(Broken, "(?s)did not get ready. It said last:.*no space left"):
                Machine("store", "run").wait_for_api()

    def test_a_desk_that_dies_or_refuses_is_named_at_once(self):
        docker = ScriptedDocker(self, deadly="states", answers={"everything": {"problem": "ValueError: /apis answered 500"}})
        one = Machine("store", "run-23").open()
        self.addCleanup(one.close)
        with self.assertRaisesRegex(Broken, "The desk could not do it. ValueError: /apis answered 500"):
            one.ask("everything")
        self.assertEqual(one.ask("log_of", name="staging"), {})
        for _ in range(2):  # The first question kills it, and the second one finds nobody.
            with self.assertRaisesRegex(Broken, "The desk stopped working"):
                one.ask("states", seconds=30)
        self.assertEqual(len(docker.calls("start", "--attach")), 1)

    def test_a_wait_ends_when_somebody_stops_the_run(self):
        docker, calls = ScriptedDocker(self), []

        def stop():
            calls.append(1)
            if len(calls) > 5:
                raise machine.Stopped("cancelled")

        docker.plan(answers={"/readyz": {"status": 503}})  # A cluster that never gets ready.
        one = Machine("store", "run-24", stop=stop)
        with self.assertRaises(machine.Stopped):
            one.open()
        one.close()
        self.assertEqual(docker.exists(), [])
        with self.assertRaises(machine.Stopped):  # Also while it asks nobody but itself.
            one.until(lambda: None, 5, "Nobody came.")
        with self.assertRaisesRegex(Broken, "Nobody came."):
            Machine("store", "run-25").until(lambda: None, 0.05, "Nobody came.")

    def test_a_power_cut_stops_and_starts_the_same_computer(self):
        docker = ScriptedDocker(self)
        one = Machine("store", "run-26").open()
        self.addCleanup(one.close)
        one.restart()
        self.assertEqual([call[0] for call in docker.calls() if call[0] == "kill" or call == ["start", one.node]], ["start", "kill", "start"])
        self.assertEqual(len(docker.calls("create", "--name")), 2)

    def test_a_client_that_hangs_or_fails_is_a_broken_run(self):
        docker = ScriptedDocker(self, fail=[{"when": ["kill"], "say": "No such container"}])
        with self.assertRaisesRegex(Broken, "docker kill failed: No such container"):
            machine.docker("kill", "x")
        (docker.state / "docker.py").write_text("import time; time.sleep(20)\n")
        with self.assertRaisesRegex(Broken, "Docker did not answer in time: docker ps"):
            machine.docker("ps", timeout=0.3)


class ArchiveTest(unittest.TestCase):
    def test_one_file_holds_both_images_under_the_names_that_the_cluster_knows(self):
        for named_images in (True, False):  # Docker writes a name only for an image that has a tag.
            with self.subTest(named=named_images):
                docker = ScriptedDocker(self, named=named_images)
                place = machine.archive()
                with tarfile.open(place) as whole:
                    names = whole.getnames()
                    index = json.load(whole.extractfile("index.json"))
                    self.assertEqual(json.load(whole.extractfile("oci-layout")), {"imageLayoutVersion": "1.0.0"})
                    self.assertEqual([entry["annotations"] for entry in index["manifests"]], [{"io.containerd.image.name": name} for name in machine.IMAGES])
                    for entry, image in zip(index["manifests"], machine.IMAGES.values(), strict=True):
                        body = whole.extractfile(f"blobs/{entry['digest'].replace(':', '/')}").read()
                        self.assertEqual((digest(body), len(body)), (entry["digest"], entry["size"]))
                        about = json.loads(body)
                        self.assertEqual(about["image"], image)
                        for layer in about["layers"]:
                            self.assertEqual(digest(whole.extractfile(f"blobs/sha256/{layer}").read()), f"sha256:{layer}")
                self.assertEqual(len(names), len(set(names)))  # Both images share a layer, and it is there once.
                self.assertEqual(len([name for name in names if name.startswith("blobs/")]), 5)
                self.assertEqual(machine.archive(), place)
                self.assertEqual(len(docker.calls("save")), 2)  # The second time, it only looks.
                self.assertEqual([path.name for path in place.parent.iterdir()], [place.name])

    def test_an_image_that_cannot_be_saved_leaves_no_archive(self):
        docker = ScriptedDocker(self, fail=[{"when": ["save", "pause"], "say": "no space left on device"}])
        old, young = (machine.scratch() / f"images-0123456789ab.{number}.part" for number in (1, 2))  # Other processes have begun them.
        for draft in (old, young):
            draft.write_text("half")
        os.utime(old, (0, 0))
        with self.assertRaisesRegex(Broken, "no space left"):
            machine.archive()
        self.assertEqual([*machine.scratch().iterdir()], [young])
        docker.plan()
        with tarfile.open(machine.archive()) as whole:
            self.assertEqual(len(json.load(whole.extractfile("index.json"))["manifests"]), 2)


class SourceTest(unittest.TestCase):
    ROWS = [{"event_id": name} for name in "ABAC"]

    def test_it_hands_out_in_order_and_repeats_what_nobody_has_confirmed(self):
        source = desk.Source("password", self.ROWS, 2)
        first = {"number": 0, "delivery": {"event_id": "A"}}
        self.assertEqual([source.next(), source.next()], [first, first])
        source.confirm(1)  # Nobody has this delivery yet.
        self.assertEqual(source.next(), first)
        source.confirm(0)
        source.confirm(0)
        self.assertEqual(source.next(), {"number": 1, "delivery": {"event_id": "B"}})
        source.confirm(1)
        self.assertEqual((source.next(), source.next(), len(source.waiting)), ({"later": True}, {"later": True}, 2))
        source.open_until = 4
        for number, name in ((2, "A"), (3, "C")):
            self.assertEqual(source.next(), {"number": number, "delivery": {"event_id": name}})
            source.confirm(number)
        self.assertEqual((source.next(), source.waiting), ({"empty": True}, []))
        self.assertEqual([what for what, _ in source.log], ["sent"] * 3 + ["confirmed", "sent", "confirmed"] + ["sent", "confirmed"] * 2)

    def test_a_password_opens_one_environment(self):
        self.enterContext(patch.dict(desk.sources, clear=True))
        for name in ENVIRONMENTS:
            desk.open_source(name, f"password of {name}", self.ROWS, 2)
        server = desk.Shop(("127.0.0.1", 0), desk.Counter)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.shutdown)

        def ask(place, password, body=None):
            line = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            with contextlib.closing(line):
                line.request("GET" if body is None else "POST", place, None if body is None else json.dumps(body),
                             {} if password is None else {"Authorization": f"Bearer {password}"})
                answer = line.getresponse()
                return answer.status, json.loads(answer.read())

        first = (200, {"number": 0, "delivery": {"event_id": "A"}})
        self.assertEqual(ask("/staging", "password of staging"), first)
        for place, password in (("/staging", "password of production"), ("/staging", None), ("/staging", ""), ("/nowhere", "password of staging")):
            with self.subTest(place=place, password=password):
                self.assertEqual(ask(place, password), (403, {}))
                self.assertEqual(ask(place, password, {"number": 0}), (403, {}))
        self.assertEqual(ask("/staging", "password of staging"), first)  # Nobody without the password has confirmed anything.
        self.assertEqual(ask("/staging", "password of staging", {"number": 0}), (200, {}))
        self.assertEqual((desk.log_of("staging")["left"], desk.log_of("production")["left"]), (3, 4))
        # A worker that could not get its new password still runs. The director has to go on, or no check would see why.
        before = [desk.log_of(name)["asked"] for name in ENVIRONMENTS]
        self.assertEqual((ask("/staging", "an old password"), before[0]), ((403, {}), 0))
        self.assertEqual([desk.log_of(name)["asked"] for name in ENVIRONMENTS], [0, before[1] + 1])
        desk.change_password("staging", "a new one")
        self.assertEqual(ask("/staging", "password of staging")[0], 403)
        self.assertEqual(ask("/staging", "a new one")[1]["number"], 1)
        desk.go_on("staging", 4)
        self.assertEqual(desk.sources["staging"].open_until, 4)


class WordsTest(unittest.TestCase):
    def test_the_sentence_that_matters(self):
        done = "Apply complete! Resources: 4 added, 0 changed, 0 destroyed."
        for said, wanted in (
                (f"module.rewards: Creating...\n\n{done}\n", done),
                (f"{done}\n\nOutputs:\n\nname = 1\n", done),
                ("Destroy complete! Resources: 0 destroyed.\n", "Destroy complete! Resources: 0 destroyed."),
                ("No changes. Everything is there.\n\nTerraform has compared.\n", "No changes. Everything is there."),
                (f"No changes. No objects need to be destroyed.\n\n{done}", done),
                ("╷\n│ Error: no lock\n│ \n│ Error message: somebody has it\n│ Lock Info:\n╵\n", "Error: no lock Error message: somebody has it"),
                (f"{done}\n╷\n│ Error: first\n╵\n╷\n│ Error: second\n╵\n", "Error: first Error: second"),
                ("Error: alone", "Error: alone"), ("one\ntwo\n", "two"), ("", ""), ("\n│\n╵\n", "")):
            with self.subTest(said=said):
                self.assertEqual(story.brief(said), wanted)
        self.assertEqual((len(story.brief("Error: " + "x" * 999)), len(story.brief("x" * 999))), (400, 400))

    def test_the_numbers_of_terraform(self):
        director = story.Story(PretendedMachine(), project_files(), b"", {"incident": "state", **SAFE}, 1)
        for out, planned, done in (
                ("Plan: 4 to add, 0 to change, 4 to destroy.\nApply complete! Resources: 4 added, 0 changed, 4 destroyed.", [4, 0, 4], [4, 0, 4]),
                ("Plan: 0 to add, 0 to change, 4 to destroy.\nDestroy complete! Resources: 4 destroyed.", [0, 0, 4], [0, 0, 4]),
                ("No changes. Nothing to do.\nApply complete! Resources: 0 added, 0 changed, 0 destroyed.", [0, 0, 0], [0, 0, 0]),
                ("Plan: 1 to add, 0 to change, 0 to destroy.\nError: no", [1, 0, 0], None), ("Error: no", None, None)):
            director.step("build", "staging", "staging", {"code": 0, "out": out}, look=False)
            self.assertEqual([director.rows["steps"][-1][name] for name in ("planned", "done")], [planned, done], out)


class JudgeTest(unittest.TestCase):
    def test_every_recorded_story_has_its_end(self):
        for request in STORIES[:-1]:
            with self.subTest(story=named(request)):
                rows, choice = story_of(request)["datasets"], tuple(request[name] for name in BELONGS[request["incident"]])
                found, wanted = judge({**SAFE, **request}, rows, DELIVERIES), acceptance.ENDS[request["incident"]][choice]
                self.assertEqual(found["found"], wanted)
                self.assertEqual(found["wanted"], {"awards": 3, "points": 25})
                self.assertEqual(found["right"], wanted in ("both", "refused", "nothing", "kept", "clean"))
                self.assertEqual(found["production_unharmed"], wanted not in ("everything",) and not (wanted == "lost" and request["incident"] == "state"))
                self.assertEqual(found["points"]["production"], 25 if found["production_unharmed"] else 0)
                self.assertEqual(len(found["doors"]), 9 if request["incident"] == "theft" else 0)
        lost = judge({**SAFE, "incident": "restart"}, story_of({"incident": "restart", "ledger": "container", "restart": "pod"})["datasets"], DELIVERIES)
        self.assertEqual((lost["points"], lost["awards"]), ({"production": 25, "staging": 17}, {"production": 3, "staging": 2}))
        rest = judge({**SAFE, "incident": "teardown"}, story_of({"incident": "teardown", "teardown": "by_hand"})["datasets"], DELIVERIES)
        self.assertEqual({kind for kind, _ in rest["left"]}, {"ConfigMap", "Secret", "PersistentVolumeClaim", "PersistentVolume"})

    def test_other_deliveries_change_what_is_expected(self):
        rows = story_of({"incident": "state"})["datasets"]
        request = {**SAFE, "incident": "state"}
        more = DELIVERIES + '{"event_id": "D", "player": 1, "points": 5}\n'
        for name, deliveries, awards in (("one more", more, 4), ("one less", DELIVERIES.splitlines()[0], 1), ("other points", DELIVERIES.replace("9", "10"), 3)):
            with self.subTest(deliveries=name):
                found = judge(request, rows, deliveries)
                self.assertEqual((found["found"], found["right"], found["wanted"]["awards"]), ("other", False, awards))
        for row in rows["seen"]:  # A project with one more delivery, which both workers have written down.
            if row["step"] == 4:
                row["awards"].append({"event_id": "D", "player": 1, "points": 5})
        self.assertEqual(judge(request, rows, more)["found"], "both")

    def test_rows_of_a_changed_project(self):
        def change(request, edit):
            rows = story_of(request)["datasets"]
            edit(rows, {row["environment"]: row for row in rows["seen"][-2:]})
            return judge({**SAFE, **request}, rows, DELIVERIES)

        state, theft, restart, teardown = ({"incident": incident} for incident in ("state", "theft", "restart", "teardown"))
        for name, request, edit, found in (
                ("production without a worker", state, lambda rows, end: end["production"].update(worker=None), "other"),
                ("staging without a worker, but with its deployment", state, lambda rows, end: end["staging"].update(worker=None), "other"),
                ("one more object in production", state, lambda rows, end: end["production"]["objects"].append(["Service", "worker", 1]), "other"),
                ("one more object in staging", state, lambda rows, end: end["staging"]["objects"].append(["Service", "worker", 1]), "both"),
                ("a new claim in production", restart, lambda rows, end: end["production"]["objects"].remove(["PersistentVolumeClaim", "ledger", 1]), "other"),
                ("an award less in staging", restart, lambda rows, end: end["staging"]["awards"].pop(), "lost"),
                ("an award with other points", restart, lambda rows, end: end["staging"]["awards"][0].update(points=1), "lost"),
                ("an additional object after the teardown", teardown, lambda rows, end: end["staging"]["objects"].append(["Service", "worker", 1]), "rest"),
                ("a new empty disk after the teardown", teardown, lambda rows, end: end["staging"].update(
                    objects=[*end["staging"]["objects"], ["PersistentVolume", "ledger-staging", 2]], disk=[]), "clean"),
                ("no doors at all", theft, lambda rows, end: rows.pop("doors"), "other"),
                ("a door that did not answer", theft, lambda rows, end: rows["doors"][0].update(status=0), "nothing"),
                ("no door that answers", theft, lambda rows, end: [row.update(status=0) for row in rows["doors"]], "other")):
            with self.subTest(project=name):
                self.assertEqual(change(request, edit)["found"], found)

    def test_a_table_that_is_missing_has_no_verdict(self):
        source = {**project_files(), "parameters.json": json.dumps({"seed": 42, "incident": "state", **SAFE}).encode()}
        summary = ClusterLab.summary
        for name in ("seen", "steps"):
            rows = story_of({"incident": "state"})["datasets"]
            self.assertIsNotNone(summary(None, source, rows))
            for value in (None, [], [{}], [{"step": 1}]):
                with self.subTest(table=name, value=value):
                    others = {key: table for key, table in rows.items() if key != name}
                    self.assertIsNone(summary(None, source, others if value is None else {**others, name: value}))
        for text in (b"nothing", b"[]", b'{"incident": "fire"}'):
            self.assertIsNone(summary(None, {**source, "parameters.json": text}, story_of({"incident": "state"})["datasets"]))


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.evidence = evidence()

    def test_published_evidence_is_complete_and_current(self):
        acceptance.validate_evidence(self.evidence)
        self.assertNotRegex(json.dumps(self.evidence), r"/Users/|/home/|/Volumes/|/private/|/var/|eyJ[\w-]{20}|BEGIN CERTIFICATE|\b(10|172|192)\.\d+\.\d+\.\d+\b")

    @unittest.skipIf(EVIDENCE != ROOT / "docs/evidence/cluster.json", "This file is not published")
    def test_published_evidence_comes_from_a_commit_that_everybody_can_look_at(self):
        self.assertEqual({run["attempt"]["manifest"]["code"]["dirty"] for part in acceptance.PLAN for run in self.evidence[part]}, {False})

    def trust_the_recorded_code(self):
        """Let each change below be found on its own, also while the evidence is older than the code."""
        manifest = self.evidence["stories"][0]["attempt"]["manifest"]
        self.enterContext(patch.object(runs, "RUNNER_DIGEST", manifest["code"]["runner_digest"]))
        self.enterContext(patch.object(acceptance, "HOST_DIGEST", self.evidence["host"]["code"]))
        self.enterContext(patch.object(acceptance, "source_digests", lambda files: (manifest["input"]["files"], manifest["code"]["digest"])))

    def places(self, value, way=()):
        """Yield the way to each single value. The items of a list are alike, so its last one is enough."""
        if isinstance(value, (dict, list)) and value:
            for name in value if isinstance(value, dict) else [len(value) - 1]:
                yield from self.places(value[name], (*way, name))
        else:
            yield way

    def edited(self, way):
        found, (*path, last) = evidence(), way
        place = found
        for name in path:
            place = place[name]
        value = place[last]
        if value is None or isinstance(value, bool):
            place[last] = not value
        else:
            place[last] = {**value, "x": []} if isinstance(value, dict) else value + (1 if isinstance(value, int) else "0" if isinstance(value, str) else ["x"])
        return found

    def test_every_edit_of_a_sealed_field_is_refused(self):
        self.trust_the_recorded_code()
        ways = [*self.places(self.evidence)]
        self.assertGreater(len(ways), 100)
        for way in ways:
            with self.subTest(way=way), self.assertRaises(ValueError):
                acceptance.validate_evidence(self.edited(way))
        with self.assertRaisesRegex(ValueError, "Somebody edited"):
            acceptance.validate_evidence(self.edited(("days", 0, "datasets", "steps", 0, "said")))

    def test_every_edit_of_a_record_is_refused_even_with_a_new_seal(self):
        """Somebody who computes the seal again can change only what nothing else in the evidence reveals."""
        self.trust_the_recorded_code()
        free = set()
        record = evidence()["stories"][3]
        ways = [("stories", 3, *way) for way in self.places({"request": record["request"], "attempt": record["attempt"]})]
        for way in [("kind",), ("generated_utc",), ("host", "code"), *ways]:
            try:
                acceptance.validate_evidence(acceptance.sealed(self.edited(way)))
                free.add(way)
            except ValueError:
                pass
        self.assertEqual(free, set())

    def test_records_that_do_not_fit_together_block_the_build(self):
        self.trust_the_recorded_code()
        acceptance.validate_evidence(self.evidence)
        record = lambda e, part="stories", number=4: e[part][number]["attempt"]["manifest"]
        everybody = lambda e: [run["attempt"]["manifest"] for part in acceptance.PLAN for run in e[part]]
        zero = "sha256:" + "0" * 64

        def swap(e):
            first, second = e["stories"][:2]
            first["attempt"], second["attempt"] = second["attempt"], first["attempt"]

        def measure(run):
            run["attempt"]["manifest"]["output"].update(digest=rows_digest(run["datasets"]))

        def move(manifest, **span):
            """Let a run happen earlier, as if it came from another recording. Its ID holds the time as well."""
            times = manifest["timestamps"]
            for name, text in times.items():
                times[name] = f"{acceptance.moment(text) - timedelta(**span):%Y-%m-%dT%H:%M:%S.%fZ}"
            manifest["run_id"] = f"run-{re.sub('[-:.]', '', times['created'])}-{manifest['run_id'][-8:]}"

        def from_the_future(e):
            for one in everybody(e):
                move(one, days=-9999)
            e.update(generated_utc=f"{acceptance.moment(e['generated_utc']) + timedelta(days=9999):%Y-%m-%dT%H:%M:%S.%fZ}")

        for name, change in {
            "missing story": lambda e: e["stories"].pop(), "missing day": lambda e: e["days"].pop(), "no days": lambda e: e.pop("days"),
            "two stories in another order": lambda e: e["stories"].reverse(),
            "0 instead of false": lambda e: e["stories"][0]["request"].update(slip=0),
            "older checks": lambda e: e["host"].update(code=zero), "another runner": lambda e: record(e)["code"].update(runner_digest=zero),
            "another project": lambda e: record(e)["code"].update(digest=zero),
            "another image": lambda e: [one["dependencies"].update(image=f"python@{zero}") for one in everybody(e)],
            "other tools in one story": lambda e: (e["stories"][4]["datasets"]["cluster"][0].update(tools=f"{machine.TOOLS}@{zero}"), measure(e["stories"][4])),
            "leftover cluster": lambda e: e["days"][0]["attempt"]["cleanup"].update(container_removed=False),
            "1 instead of true": lambda e: e["days"][0]["attempt"]["cleanup"].update(container_removed=1),
            "swapped runs": swap, "one run for two stories": lambda e: e["stories"][1].update(attempt=e["stories"][0]["attempt"]),
            "one project for two stories": lambda e: record(e).update(project_id=record(e, number=5)["project_id"]),
            "failed story": lambda e: record(e).update(status="failed", output=None),
            "reason to fail": lambda e: e["stories"][0]["attempt"].update(reason="It broke."),
            "log in an attempt": lambda e: e["stories"][0]["attempt"].update(log=""), "remark at the top": lambda e: e.update(remark="All is well."),
            "remark about the host": lambda e: e["host"].update(remark="x"), "remark beside a run": lambda e: e["stories"][4].update(remark="x"),
            "changed row": lambda e: e["stories"][4]["datasets"]["steps"][0].update(said="All is well."),
            "additional row": lambda e: e["stories"][4]["datasets"]["steps"].append({}),
            "additional table": lambda e: e["stories"][4]["datasets"].update(remarks=[]),
            "more memory": lambda e: [one["limits"].update(memory_mb=512) for one in everybody(e)],
            "another computer": lambda e: record(e)["dependencies"].update(machine="another"),
            "another commit": lambda e: record(e)["code"].update(revision="0" * 40),
            "no commit": lambda e: [one["code"].update(revision=None, dirty=None) for one in everybody(e)],
            "run of a recording an hour before": lambda e: move(record(e), hours=1), "recording with a pause": lambda e: [
                move(run["attempt"]["manifest"], minutes=30) for run in e["stories"][:9]],
            "recording from the future": from_the_future,
            "two stories with one ID": lambda e: record(e).update({name: record(e, number=5)[name] for name in ("run_id", "timestamps")}),
            "end before the beginning": lambda e: record(e)["timestamps"].update(finished=record(e)["timestamps"]["created"].replace("20", "19", 1)),
            "ID of another time": lambda e: record(e).update(run_id=record(e, number=9)["run_id"][:-8] + "00000000"),
            "evidence older than its runs": lambda e: e.update(generated_utc="2020-01-01T00:00:00.000000Z"),
            "evidence from the future": lambda e: e.update(generated_utc="2999-01-01T00:00:00.000000Z"),
            "a day that does not exist": lambda e: e.update(generated_utc="2026-02-30T00:00:00.000000Z"), "no time": lambda e: e.update(generated_utc=None),
        }.items():
            found = evidence()
            change(found)
            with self.subTest(change=name), self.assertRaises(ValueError):
                acceptance.validate_evidence(acceptance.sealed(found))

    def test_older_code_asks_for_a_new_recording(self):
        for place, name in ((acceptance, "HOST_DIGEST"), (runs, "RUNNER_DIGEST")):
            self.trust_the_recorded_code()
            with patch.object(place, name, "sha256:" + "0" * 64), self.assertRaisesRegex(ValueError, "Record it again: python -m cluster.acceptance"):
                acceptance.validate_evidence(self.evidence)


if __name__ == "__main__":
    unittest.main()
