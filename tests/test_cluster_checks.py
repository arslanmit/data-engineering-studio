"""Break the recorded stories of the cluster in one way at a time, and require the acceptance check that is meant to notice.

Nothing here needs Docker. The recorded rows are changed, and never the project. test_cluster_projects.py does that in real clusters.
"""

import contextlib
import functools
import io
import json
import random
import re
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from cluster import acceptance, lab, paper
from cluster import runner as cluster_runner
from tests.cluster_support import evidence, pretended, rights_in
from tests.workspace_support import ROOT, removed
from workspace_runner import container
from workspace_runner.manifest import digest, rows_digest

SAME = acceptance.same_choices_give_the_same_rows
COMPLETE, STATES, LOCK, RIGHTS = (acceptance.every_story_is_complete, acceptance.states_never_meet, acceptance.lock_stops_only_its_own_state,
                                  acceptance.rights_are_enough_and_none_is_spare)
DOORS, THIEF, AWARDS, TEARDOWN = (acceptance.nobody_opens_a_foreign_door, acceptance.thief_reaches_what_the_worker_may,
                                  acceptance.awards_survive_where_they_should, acceptance.teardown_leaves_nothing_behind)
PRODUCTION, PREDICTED, LEFT = acceptance.production_never_notices, acceptance.every_story_goes_as_predicted, acceptance.nothing_of_a_cluster_is_left


def story(incident, *choice):
    return {"incident": incident, **dict(zip(lab.BELONGS[incident], choice, strict=True))}


OWN, SLIP, SPACES, MIXED, ONE = (story("state", *choice) for choice in (
    ("own_state", False), ("own_state", True), ("workspaces", False), ("workspaces", True), ("one_state", False)))
NO_KEY, EDIT, CROWN = (story("theft", rights) for rights in ("none", "edit", "cluster_admin"))
KILLED, MOVED, POWER, IN_POD, IN_CONTAINER = (story("restart", *choice) for choice in (
    ("volume", "process"), ("volume", "pod"), ("volume", "computer"), ("empty_dir", "pod"), ("container", "process")))
DESTROYED, BY_HAND, EMPTY = (story("teardown", way) for way in ("destroy", "by_hand", "empty_state"))
DAY = {"incident": "day"}


# Ways to find a row

def step(rows, event, environment=None):
    return next(row for row in rows["steps"] if row["event"] == event and environment in (None, row["environment"]))


def number_of(rows, event, environment=None):
    return len(rows["steps"]) if event == "end" else step(rows, event, environment)["step"]


def seen(rows, event, environment, after=None):
    """Return what a step showed of an environment. `after` tells two steps with the same name apart."""
    number = number_of(rows, event, after)
    return next(row for row in rows["seen"] if (row["step"], row["environment"]) == (number, environment))


def state(rows, event, room, after=None):
    return next(row for row in rows["states"] if (row["step"], row["room"]) == (number_of(rows, event, after), f"state-{room}"))


def door(rows, name, who="thief"):
    return next(row for row in rows["doors"] if (row["door"], row["who"]) == (name, who))


def right(rows, who="staging", room="rewards-staging", resource="configmaps", verb="get"):
    return next(row for row in rows["rights"] if (row["who"], row["room"], row["resource"], row["verb"]) == (who, room, resource, verb))


def without(rows, dataset, row):
    rows[dataset].remove(row)


def another(rows, dataset, row, **facts):
    rows[dataset].append({**row, **facts})


def replace_object(picture, kind, number=2):
    next(thing for thing in picture["objects"] if thing[0] == kind)[2] = number


def lose_object(picture, kind):
    picture["objects"] = [thing for thing in picture["objects"] if thing[0] != kind]


def exchange(first, second, *names):
    for name in names:
        first[name], second[name] = second[name], first[name]


def shorten(rows):
    """Take the last step away, with everything that it showed."""
    last = rows["steps"].pop()["step"]
    for name in ("seen", "states"):
        rows[name] = [row for row in rows[name] if row["step"] != last]


# What is wrong with the recording, the check that must notice, the story and the change.
BROKEN = {
    "a story without states": (COMPLETE, OWN, lambda r: r.pop("states")),
    "a table that nobody expects": (COMPLETE, OWN, lambda r: r.update(doors=[])),
    "a theft without doors": (COMPLETE, NO_KEY, lambda r: r.pop("doors")),
    "a day without rights": (COMPLETE, DAY, lambda r: r.pop("rights")),
    "a day that does not count the rest": (COMPLETE, DAY, lambda r: r.pop("rest")),
    "a step that is missing": (COMPLETE, DAY, lambda r: r["steps"].pop(3)),
    "a step with a wrong number": (COMPLETE, OWN, lambda r: r["steps"][-1].update(step=9)),
    "a step after which nobody looked at staging": (COMPLETE, OWN, lambda r: without(r, "seen", seen(r, "build", "staging"))),
    "a step after which somebody looked at staging twice": (COMPLETE, OWN, lambda r: another(r, "seen", seen(r, "build", "staging"))),
    "two descriptions of one cluster": (COMPLETE, OWN, lambda r: another(r, "cluster", r["cluster"][0])),
    **{f"another {name} of the cluster": (COMPLETE, KILLED, lambda r, name=name, value=value: r["cluster"][0].update({name: value})) for name, value in {
        "kubernetes": "v1.36.0+k3s1", "terraform": "1.16.0", "provider": "3.5.0", "node": "rancher/k3s:latest", "worker": "python:3.12", "pause": "pause",
        "node_mb": 4096, "desk_mb": 64, "tools": "studio-cluster-tools:latest"}.items()},

    "two states with the same object": (STATES, OWN, lambda r: state(r, "end", "staging")["holds"].append(state(r, "end", "production")["holds"][0])),
    "work on staging that moves the state of production": (STATES, OWN, lambda r: [
        row.update(version=row["version"] + 1) for row in r["states"] if row["room"] == "state-production" and row["step"] >= 3]),
    "work on staging that starts a new state for production": (STATES, OWN, lambda r: [
        row.update(line=2) for row in r["states"] if row["room"] == "state-production" and row["step"] >= 3]),
    "work on staging that takes an object out of the state of production": (STATES, OWN, lambda r: [
        row["holds"].pop() for row in r["states"] if row["room"] == "state-production" and row["step"] >= 3]),
    "work on staging that loses the state of production": (STATES, OWN, lambda r: without(r, "states", state(r, "build", "production", "staging"))),
    "work on production that moves the state of staging": (STATES, DAY, lambda r: state(r, "change", "staging", "production").update(version=9)),
    "a key of staging that opens the state of production": (STATES, SLIP, lambda r: step(r, "build", "staging").update(status=0)),
    "a slip that ends for another reason": (STATES, SLIP, lambda r: step(r, "build", "staging").update(said="Error: no such folder")),

    "a second Terraform that nobody stops": (LOCK, DAY, lambda r: step(r, "second_try").update(status=0)),
    "a second Terraform that stops for another reason": (LOCK, DAY, lambda r: step(r, "second_try").update(said="Error: no such folder")),
    "staging that cannot go on beside the lock": (LOCK, DAY, lambda r: step(r, "change", "staging").update(status=1)),
    "production that cannot go on after the question": (LOCK, DAY, lambda r: step(r, "change", "production").update(status=1)),
    "staging that waits for production": (LOCK, DAY, lambda r: exchange(
        step(r, "change", "staging"), step(r, "change", "production"), "environment", "who", "folder")),
    "a second Terraform before the lock": (LOCK, DAY, lambda r: exchange(step(r, "question"), step(r, "second_try"), "step")),

    "a right that nobody uses": (RIGHTS, DAY, lambda r: right(r).update(used=False)),
    "a request without a right": (RIGHTS, DAY, lambda r: right(r).update(granted=False)),
    "a right that is missing": (RIGHTS, DAY, lambda r: without(r, "rights", right(r))),
    "one more right, which is used": (RIGHTS, DAY, lambda r: another(r, "rights", right(r), verb="watch")),
    "a right in a room of the other environment": (RIGHTS, DAY, lambda r: another(r, "rights", right(r), room="rewards-production")),
    "a request that was refused": (RIGHTS, DAY, lambda r: another(r, "rights", right(r), verb="watch", granted=False, used=False, refused=True)),
    "a binding that somebody else shares": (PREDICTED, DAY, lambda r: r["platform"][0]["bindings"].__setitem__(
        1, r["platform"][0]["bindings"][1] + ", ServiceAccount rewards-production/default")),
    "a binding for everybody": (PREDICTED, OWN, lambda r: r["platform"][0]["bindings"].append("everywhere/all: ClusterRole view for Group system:serviceaccounts")),
    "an object in the room of a state": (PREDICTED, OWN, lambda r: r["platform"][2]["objects"]["state-staging"].append("Secret note")),
    "a platform that nobody has looked at": (COMPLETE, OWN, lambda r: r["platform"].pop()),
    "two workers on one ledger": (PREDICTED, OWN, lambda r: r["seen"][-1].update(pods=2)),
    "a worker of production with a key": (PREDICTED, OWN, lambda r: next(row for row in r["seen"] if row["worker"])["worker"].update(key=True)),
    "a right of the worker": (RIGHTS, DAY, lambda r: another(r, "rights", right(r), who="worker of staging")),
    "a right for a name that nobody uses": (RIGHTS, DAY, lambda r: another(r, "rights", right(r), name="note", used=False)),
    "a right that stands in two rows": (RIGHTS, DAY, lambda r: another(r, "rights", right(r))),

    "a deployer who reads the state of the other one": (DOORS, DAY, lambda r: door(r, "read the state of production", "staging").update(status=200)),
    "a worker who starts a pod in the other room": (DOORS, DAY, lambda r: door(r, "start a pod in staging", "worker of production").update(status=201)),
    "a deployer who makes a key that never ends": (DOORS, DAY, lambda r: door(
        r, "make a key that never ends for the deployer of staging", "staging").update(status=201)),
    "a door that needs no key": (DOORS, DAY, lambda r: door(r, "take the lock of staging", "nobody").update(status=200)),
    "a door that asks for no key but refuses": (DOORS, DAY, lambda r: door(r, "take the lock of staging", "nobody").update(status=403)),
    "a door that does not exist": (DOORS, DAY, lambda r: door(r, "delete the ledger of production", "administrator").update(status=404)),
    "a key that nobody has tried": (DOORS, DAY, lambda r: without(r, "doors", door(r, "create a disk from staging", "nobody"))),
    "a door that nobody has tried": (DOORS, DAY, lambda r: r.update(doors=[row for row in r["doors"] if row["door"] != "create a room from staging"])),
    "a pod that may run as root": (DOORS, DAY, lambda r: door(r, "start a pod as root in staging", "administrator").update(status=201, reason=None)),
    "a pod that may run as root in production only": (DOORS, DAY, lambda r: door(r, "start a pod as root in production", "administrator").update(status=201, reason=None)),
    "a pod that is refused for another reason": (DOORS, DAY, lambda r: door(r, "start a privileged pod in staging", "administrator").update(reason=None)),
    "a greedy pod that nobody has tried": (DOORS, DAY, lambda r: without(r, "doors", door(r, "start a privileged pod in staging", "administrator"))),

    "a thief without a key who opens a door": (THIEF, NO_KEY, lambda r: door(r, "read the password of staging").update(status=200)),
    "a thief with a key to staging who opens production": (THIEF, EDIT, lambda r: door(r, "read the password of production").update(status=200)),
    "a thief with a key to staging who opens too little": (THIEF, EDIT, lambda r: door(r, "start a program in staging").update(status=403)),
    "a thief with every right who opens too little": (THIEF, CROWN, lambda r: door(r, "become the administrator").update(status=403)),
    "a thief who leaves a door out": (THIEF, NO_KEY, lambda r: without(r, "doors", door(r, "become the administrator"))),
    "a thief who tries another door": (THIEF, NO_KEY, lambda r: door(r, "become the administrator").update(door="look out of the window")),
    "a worker with a key that opens nothing": (THIEF, NO_KEY, lambda r: [row.update(key=True, status=403) for row in r["doors"]]),
    "a worker without the key of its design": (THIEF, CROWN, lambda r: [row.update(key=False) for row in r["doors"]]),
    "a refusal although the API asks for a key": (THIEF, NO_KEY, lambda r: door(r, "become the administrator").update(status=403)),
    "a thief in a day who opens a door": (THIEF, DAY, lambda r: door(r, "delete the worker of production").update(status=200)),

    "an award that a new process does not find": (AWARDS, KILLED, lambda r: seen(r, "stop_process", "staging")["awards"].pop()),
    "an award that a new pod does not find": (AWARDS, MOVED, lambda r: seen(r, "stop_pod", "staging")["awards"].clear()),
    "an award with other points after the power cut": (AWARDS, POWER, lambda r: seen(r, "stop_computer", "staging")["awards"][0].update(points=9)),
    "an award that outlives its pod in a folder of the pod": (AWARDS, IN_POD, lambda r: seen(r, "stop_pod", "staging").update(
        awards=seen(r, "build", "staging", "staging")["awards"])),
    "an award that outlives its container": (AWARDS, IN_CONTAINER, lambda r: seen(r, "stop_process", "staging").update(
        awards=seen(r, "build", "staging", "staging")["awards"])),
    "a worker with one award before the restart": (AWARDS, KILLED, lambda r: [
        seen(r, event, "staging", after)["awards"].pop() for event, after in (("build", "staging"), ("stop_process", None))]),
    "a process that nobody has stopped": (AWARDS, KILLED, lambda r: seen(r, "stop_process", "staging")["worker"].update(starts=1)),
    "a process that ended by itself": (AWARDS, KILLED, lambda r: seen(r, "stop_process", "staging")["worker"].update(ended=0)),
    "a pod that nobody has deleted": (AWARDS, MOVED, lambda r: seen(r, "stop_pod", "staging")["worker"].update(pod=1)),
    "a computer that nobody has stopped": (AWARDS, POWER, lambda r: seen(r, "stop_computer", "staging")["worker"].update(starts=1)),
    "an award that is lost in the middle of a day": (AWARDS, DAY, lambda r: seen(r, "stop_pod", "staging")["awards"].pop()),

    "a password that a teardown leaves behind": (TEARDOWN, DESTROYED, lambda r: seen(r, "end", "staging")["objects"].append(["Secret", "source", 1])),
    "data that a teardown leaves behind": (TEARDOWN, DESTROYED, lambda r: seen(r, "end", "staging").update(disk=[])),
    "a teardown that says something else": (TEARDOWN, DESTROYED, lambda r: step(r, "destroy", "staging").update(
        said="Destroy complete! Resources: 3 destroyed.")),
    "a teardown by hand that removes the claim as well": (TEARDOWN, BY_HAND, lambda r: lose_object(seen(r, "end", "staging"), "PersistentVolumeClaim")),
    "a teardown by hand that leaves the deployment": (TEARDOWN, BY_HAND, lambda r: seen(r, "end", "staging")["objects"].append(["Deployment", "worker", 1])),
    "a teardown by hand that takes the data": (TEARDOWN, BY_HAND, lambda r: seen(r, "end", "staging").update(disk=None)),
    "an empty state that removes the worker": (TEARDOWN, EMPTY, lambda r: lose_object(seen(r, "end", "staging"), "Deployment")),
    "an empty state that does not report success": (TEARDOWN, EMPTY, lambda r: step(r, "destroy", "staging").update(said="Error: no state")),
    "an object that a day leaves behind": (TEARDOWN, DAY, lambda r: seen(r, "end", "staging")["objects"].append(["Role", "deployer", 1])),
    "a disk that a day leaves behind": (TEARDOWN, DAY, lambda r: seen(r, "end", "production").update(disk=[])),
    "a worker that a day leaves behind": (TEARDOWN, DAY, lambda r: seen(r, "end", "production").update(worker={"pod": 1, "starts": 1, "ended": None})),
    "a room that a day leaves behind": (TEARDOWN, DAY, lambda r: r["rest"][0].update(new=["Namespace /rewards-staging"])),
    "an object of the cluster that a day takes with it": (TEARDOWN, DAY, lambda r: r["rest"][0].update(missing=["ConfigMap default/kube-root-ca.crt"])),
    "a state that a day leaves behind": (TEARDOWN, DAY, lambda r: another(r, "states", r["states"][-1], step=len(r["steps"]))),

    "a new password for production, although staging is robbed": (PRODUCTION, NO_KEY, lambda r: replace_object(seen(r, "theft", "production"), "Secret")),
    "a new disk for production, although staging is torn down": (PRODUCTION, DESTROYED, lambda r: replace_object(
        seen(r, "destroy", "production"), "PersistentVolume")),
    "production without its claim": (PRODUCTION, OWN, lambda r: lose_object(seen(r, "end", "production"), "PersistentVolumeClaim")),
    "a worker of production that starts again beside staging": (PRODUCTION, KILLED, lambda r: seen(r, "stop_process", "production")["worker"].update(starts=2)),
    "production without a worker": (PRODUCTION, SLIP, lambda r: seen(r, "build", "production", "staging").update(worker=None)),
    "production that does not come back after a power cut": (PRODUCTION, POWER, lambda r: [
        seen(r, event, "production").update(worker=None) for event in ("stop_computer", "end")]),
    "production with an award less": (PRODUCTION, DESTROYED, lambda r: seen(r, "end", "production")["awards"].pop()),
    "production with a point less": (PRODUCTION, OWN, lambda r: seen(r, "end", "production")["awards"][0].update(points=7)),
    "production that changes while a day tears staging down": (PRODUCTION, DAY, lambda r: replace_object(
        seen(r, "close_rooms", "production", "staging"), "ConfigMap")),

    "a story that ends too early": (PREDICTED, OWN, shorten),
    **{f"a step with another {name}": (PREDICTED, SPACES, lambda r, name=name, value=value: step(r, "build", "staging").update({name: value}))
       for name, value in {"who": "staging", "folder": "environments/staging", "workspace": "default", "planned": [4, 0, 4], "done": [3, 0, 0], "status": 1}.items()},
    "a step in another environment": (PREDICTED, EMPTY, lambda r: step(r, "go_on").update(environment="staging")),
    "a step with another name": (PREDICTED, KILLED, lambda r: step(r, "stop_process").update(event="stop_the_process")),
    "a mistake that costs nothing": (PREDICTED, MIXED, lambda r: seen(r, "build", "production", "staging").update(
        seen(r, "build", "production", "production"), step=3)),
    "an unsafe design whose claim is not a new one": (PREDICTED, ONE, lambda r: replace_object(seen(r, "end", "staging"), "PersistentVolumeClaim")),
    "a program of the thief that is not there": (PREDICTED, EDIT, lambda r: lose_object(seen(r, "theft", "staging"), "Pod")),
    "an award that comes too early": (PREDICTED, SPACES, lambda r: seen(r, "build", "staging", "staging").update(awards=seen(r, "end", "staging")["awards"])),
    "an award that the disk does not have": (PREDICTED, SPACES, lambda r: seen(r, "end", "staging")["disk"].pop()),
    "a disk that is still there": (PREDICTED, CROWN, lambda r: seen(r, "theft", "production").update(disk=[])),
    "a worker that has started twice": (PREDICTED, SPACES, lambda r: seen(r, "end", "staging")["worker"].update(starts=2)),
    "a worker that goes on after a deletion": (PREDICTED, BY_HAND, lambda r: seen(r, "end", "staging").update(worker={"pod": 1, "starts": 1, "ended": None})),
    "a delivery that is still waiting": (PREDICTED, SPACES, lambda r: seen(r, "end", "staging").update(left=1)),
    "an object that no state holds": (PREDICTED, SPACES, lambda r: r["states"][-1]["holds"].pop()),
    "a state with another name": (PREDICTED, SPACES, lambda r: r["states"][-1].update(name="tfstate-default-rewards-2")),
    "a state in another room": (PREDICTED, SPACES, lambda r: r["states"][-1].update(room="state-staging")),
    "a complete ledger with other points": (PREDICTED, KILLED, lambda r: seen(r, "end", "staging")["awards"][2].update(points=1)),

    **{f"{name} that Docker still shows": (LEFT, OWN, lambda r, name=name: r["cluster"][0]["left"].update({name: 1}))
       for name in ("containers", "networks", "volumes")},
    "a removal that nobody could count": (LEFT, POWER, lambda r: r["cluster"][0]["left"].update(volumes_before=0)),
}

# A single edit of these fields can stay without a complaint. Each one is a gap that the README should name, or a check should close.
UNSEEN = {
    ("steps", "said"): "the words of Terraform count only where it reports an error or a teardown",
    ("doors", "status"): "an open door may say 200 or 201",
    ("rights", "name"): "a project may limit a right to a name, as long as somebody uses it",
    ("rest", "objects_before"): "it is only for the reader",
    ("cluster", "tools"): "validate_evidence compares it between the stories",
}


def runs_of(found, request):
    """Return the recorded runs of a request. A day is there twice, and both change, so that the difference between them is no help."""
    return [run for part in acceptance.PLAN for run in found[part] if run["request"] == request]


def alone(run):
    """Judge one run without the others."""
    day = run["request"] == DAY
    return {"stories": [] if day else [run], "days": [run, run] if day else []}


def complaints(found):
    return {name: problems for name, problems in acceptance.assess(found).items() if problems}


def measured_again(found):
    """Give each run the digests that belong to its rows, as if a cluster had shown them. Then seal the whole recording."""
    for part in acceptance.PLAN:
        for run in found[part]:
            run["attempt"]["manifest"]["output"] = {"digest": rows_digest(run["datasets"]), "files": {
                f"{name}/part-00000.jsonl": {"rows": len(rows), "sha256": digest(acceptance.file_of(rows))} for name, rows in run["datasets"].items()}}
    return acceptance.sealed(found)


class RecordedCase(unittest.TestCase):
    def setUp(self):
        self.evidence = evidence()

    def trust_the_recorded_code(self):
        """Let only the change of a test be what is wrong. test_cluster_lab.py asks whether the evidence is current."""
        manifest = self.evidence["stories"][0]["attempt"]["manifest"]
        self.enterContext(patch("workspace_runner.runs.RUNNER_DIGEST", manifest["code"]["runner_digest"]))
        self.enterContext(patch.object(acceptance, "HOST_DIGEST", self.evidence["host"]["code"]))
        self.enterContext(patch.object(acceptance, "source_digests", lambda files: (manifest["input"]["files"], manifest["code"]["digest"])))


class BrokenStoriesTest(RecordedCase):
    def test_the_recorded_stories_pass(self):
        self.assertEqual(complaints(self.evidence), {})

    def test_every_check_has_a_story_to_notice(self):
        self.assertEqual({check for check, _, _ in BROKEN.values()} | {SAME}, {*acceptance.CHECKS})

    def test_every_broken_story_is_noticed_by_its_check(self):
        for name, (check, request, change) in BROKEN.items():
            with self.subTest(story=name):
                run = json.loads(json.dumps(runs_of(self.evidence, request)[0]))
                self.assertEqual(complaints(alone(run)).keys() - {SAME.__name__}, set())
                change(run["datasets"])
                try:
                    found = list(check(alone(run)))
                except (LookupError, RuntimeError) as error:
                    self.fail(f"The check broke off instead of naming the problem. {type(error).__name__}: {error}")
                self.assertTrue(found, "The check did not notice.")
                self.assertTrue(all(isinstance(problem, str) and "incident=" in problem for problem in found), found)

    def test_a_day_that_is_not_like_the_other_one_is_noticed(self):
        for request, change in ((DAY, lambda runs: runs[0]["datasets"]["rest"][0].update(objects_before=1)), (DAY, lambda runs: self.evidence["days"].pop())):
            change(runs_of(self.evidence, request))
            self.assertTrue(list(SAME(measured_again(self.evidence))))

    def test_a_broken_story_cannot_be_published(self):
        """Take the first broken story of each check. All digests fit, so only the rows are wrong."""
        self.trust_the_recorded_code()
        acceptance.validate_evidence(measured_again(self.evidence))
        firsts = {check: (name, request, change) for name, (check, request, change) in reversed(BROKEN.items())}
        for check, (name, request, change) in firsts.items():
            found = evidence()
            for run in runs_of(found, request):
                change(run["datasets"])
            with self.subTest(story=name), self.assertRaisesRegex(ValueError, "Cluster evidence fails"):
                acceptance.validate_evidence(measured_again(found))


def places(value, way=()):
    """Yield the path of each single value. An empty list counts as one."""
    if isinstance(value, (dict, list)) and value:
        for name, inner in value.items() if isinstance(value, dict) else enumerate(value):
            yield from places(inner, (*way, name))
    else:
        yield way


def other(value):
    """Return another value of the same type, or something where there was nothing."""
    if value is None or isinstance(value, bool):
        return not value
    if isinstance(value, dict):
        return {**value, "x": ["x"]}
    return value + (1 if isinstance(value, int) else "x" if isinstance(value, str) else ["x"])


class EveryFieldTest(RecordedCase):
    def silent(self, run):
        """Change each value of each row once, and yield what nobody notices."""
        for dataset, rows in run["datasets"].items():
            for row in rows:
                for way in list(places(row)):
                    *path, last = way
                    place = functools.reduce(lambda value, name: value[name], path, row)
                    before, place[last] = place[last], other(place[last])
                    try:
                        noticed = complaints(alone(run)).keys() - {SAME.__name__}
                    except (LookupError, TypeError, RuntimeError):
                        noticed = True  # The command reports it as a story that published something else.
                    place[last] = before
                    if not noticed:
                        yield dataset, *("*" if isinstance(name, int) else name for name in way)

    def test_a_change_of_each_field_is_noticed_or_known_as_a_gap(self):
        found = Counter(kind for run in [*self.evidence["stories"], self.evidence["days"][0]] for kind in self.silent(run))
        self.assertEqual(found.keys() - UNSEEN.keys(), set(), "Nobody notices a change of these fields any more.")
        self.assertEqual(UNSEEN.keys() - found.keys(), set(), "A check looks at these fields now. Take them off the list.")

    def test_a_lost_row_is_always_noticed(self):
        for run in [*self.evidence["stories"], self.evidence["days"][0]]:
            for dataset, rows in run["datasets"].items():
                for number in range(len(rows)):
                    row = rows.pop(number)
                    try:
                        noticed = complaints(alone(run)).keys() - {SAME.__name__}
                    except (LookupError, RuntimeError):
                        noticed = True
                    rows.insert(number, row)
                    self.assertTrue(noticed, (run["request"], dataset, row))


class HarmlessTest(RecordedCase):
    """What the README does not promise may be different, and then no check may complain."""

    def passes(self, change):
        self.trust_the_recorded_code()
        change(self.evidence)
        acceptance.validate_evidence(measured_again(self.evidence))

    def each(self, change):
        def edit(found):
            for part in acceptance.PLAN:
                for run in found[part]:
                    change(run)
        self.passes(edit)

    def test_the_rows_of_a_table_in_another_order(self):
        """Steps have an order, and so have the attempts of the thief. Everything else is a set of rows."""
        def shuffle(run):
            chance = random.Random(42)
            for name in ("seen", "states", "rights"):
                chance.shuffle(run["datasets"].get(name, []))
            rows = run["datasets"].get("doors", [])
            thief, others = [row for row in rows if row["who"] == "thief"], [row for row in rows if row["who"] != "thief"]
            chance.shuffle(others)
            rows[:] = others + thief
        self.each(shuffle)

    def test_rights_that_count_for_single_names(self):
        """They are stricter than those of the project. Kubernetes cannot limit a list or the creation of an object in this way."""
        def limit(run):
            for row in run["datasets"].get("rights", []):
                if row["verb"] not in ("create", "list"):
                    row["name"] = {"configmaps": "program", "secrets": "source"}.get(row["resource"], "worker")
        self.each(limit)

    def test_awards_and_objects_of_a_state_in_another_order(self):
        def turn(run):
            for row in run["datasets"]["seen"]:
                row["awards"].reverse()
                (row["disk"] or []).reverse()
            for row in run["datasets"]["states"]:
                row["holds"].reverse()
        self.each(turn)

    def test_fields_in_another_order(self):
        self.each(lambda run: run.update(datasets={name: [dict(reversed(row.items())) for row in rows] for name, rows in reversed(run["datasets"].items())}))

    def test_other_words_of_terraform_about_a_success(self):
        """The checks never believe such a sentence, so another version may say it in another way."""
        def reword(run):
            for row in run["datasets"]["steps"]:
                if (row["said"] or "").startswith("Apply complete!"):
                    row["said"] = "All done."
        self.each(reword)

    def test_other_names_of_temporary_things(self):
        def rename(found):
            """Other random endings of the IDs, and the stories in other lanes, so that each one gets the project of another one."""
            manifests = [run["attempt"]["manifest"] for part in acceptance.PLAN for run in found[part]]
            projects = [manifest["project_id"] for manifest in manifests]
            for number, (manifest, project) in enumerate(zip(manifests, reversed(projects), strict=True)):
                manifest.update(project_id=project, run_id=f"{manifest['run_id'][:-8]}{number:08x}")
        self.passes(rename)

    def test_another_build_of_the_tools_on_another_computer(self):
        def move(run):
            run["datasets"]["cluster"][0]["tools"] = f"{acceptance.TOOLS}@sha256:{'7' * 64}"
            run["attempt"]["manifest"]["dependencies"].update(machine="another", python="3.12.99", packages={})
        self.each(move)


class PaperTest(unittest.TestCase):
    """The README holds the definitions. The paper must say the same without them."""

    def setUp(self):
        self.readme = (ROOT / "cluster/README.md").read_text(encoding="utf-8")

    def on_paper(self, request):
        return paper.on_paper({**lab.SAFE, **request})

    def test_the_table_of_what_a_ledger_still_holds(self):
        rows = re.findall(r"^\| `(\w+)`: [^|]*\|([^|]*)\|([^|]*)\|([^|]*)\|$", self.readme, re.MULTILINE)
        self.assertEqual([how for how, *_ in rows], ["process", "pod", "computer"])
        for how, *cells in rows:
            for ledger, cell in zip(("volume", "empty_dir", "container"), cells, strict=True):
                with self.subTest(how=how, ledger=ledger):
                    told = self.on_paper(story("restart", ledger, how))
                    after, end = told[-2]["seen"]["staging"]["awards"], told[-1]["seen"]["staging"]["awards"]
                    self.assertEqual(after, [] if cell.strip() == "nothing" else cell.strip().split(", "))
                    self.assertEqual(end, ["A", "B", "C"] if after else ["A", "C"])  # 25 points, or 17 without any error.

    def test_the_table_of_incidents(self):
        ends = lambda request: self.on_paper(request)[-1]["seen"]
        whole = ["A", "B", "C"]
        for request in (OWN, SPACES, NO_KEY, KILLED, DESTROYED, EMPTY, IN_POD, BY_HAND, EDIT, SLIP):
            self.assertEqual(ends(request)["production"]["awards"], whole, request)
        for request in (MIXED, ONE, story("state", "one_state", True)):  # Production is gone with its ledger, and staging is there.
            end = ends(request)
            self.assertEqual((end["production"]["worker"], end["production"]["disk"], end["staging"]["awards"]), (None, None, whole))
        self.assertEqual((ends(CROWN)["production"]["worker"], ends(CROWN)["production"]["disk"]), (None, None))
        self.assertIsNone(ends(SLIP)["staging"]["worker"])
        left = {kind for kind, _, _ in ends(BY_HAND)["staging"]["objects"]}
        self.assertEqual(left & {"Deployment", "Secret", "PersistentVolumeClaim"}, {"Secret", "PersistentVolumeClaim"})
        self.assertEqual(ends(BY_HAND)["staging"]["disk"], ["A", "B"])
        self.assertEqual(ends(EMPTY)["staging"]["awards"], whole)
        self.assertIsNone(ends(DESTROYED)["staging"]["disk"])
        self.assertIn(["Pod", "stranger", 1], ends(EDIT)["staging"]["objects"])
        self.assertEqual([one["planned"] for one in self.on_paper(MIXED) if one["event"] == "build"], [[4, 0, 0], [4, 0, 4]])
        self.assertEqual(self.on_paper(ONE)[2]["planned"], self.on_paper(story("state", "one_state", True))[2]["planned"])

    def test_the_table_of_rights(self):
        found = {}
        for room, objects, verbs in re.findall(r"^\| (`\w+-\*`)? ?\| ([^|]*) \| ([^|]*) \|$", self.readme, re.MULTILINE):
            kind = room.strip("`-*") or kind
            for thing in objects.split(", "):
                if thing.split()[0].isalpha() and thing.split()[0].islower() and "which" not in thing.split()[0]:
                    found.setdefault(kind, set()).update((thing.split()[0], verb) for verb in verbs.split(", "))
        self.assertEqual(found, {kind: {(resource.rpartition("/")[2], verb) for resource, verbs in rights.items() for verb in verbs}
                                 for kind, rights in acceptance.RIGHTS.items()})
        self.assertEqual(sum(map(len, found.values())), 22)
        project = rights_in(lab.project_files()["platform/main.tf"].decode())
        self.assertEqual({kind: {(resource.rpartition("/")[2], verb) for resource, verb in rights} for kind, rights in project.items()}, found)

    def test_the_numbers_in_the_text(self):
        stories, days = (acceptance.PLAN[part] for part in ("stories", "days"))
        self.assertEqual((len(stories), len(days), len(acceptance.CHECKS), len(paper.THIEF)), (21, 2, 12, 9))
        for sentence in ("plays 23 stories", "prints 12 checks", "These are 21 stories", "opens all nine doors", "has 22 of them", "tries 15 doors"):
            self.assertIn(sentence, self.readme)


class CommandTest(RecordedCase):
    """The command names what is wrong, and writes evidence only if nothing is."""

    def run_it(self, target, **stand_ins):
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(acceptance, "record", **stand_ins), patch.object(acceptance, "bury"), patch.object(cluster_runner, "images"),
              patch.object(sys, "argv", ["acceptance", "--output", str(target)]), patch.object(acceptance.runs, "identity", lambda: {"revision": "1" * 40}),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            try:
                acceptance.main()
            except SystemExit as stop:
                return stop.code, out.getvalue(), err.getvalue()
        return 0, out.getvalue(), err.getvalue()

    def test_failed_checks_are_named_and_write_no_evidence(self):
        self.trust_the_recorded_code()
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / "folder/evidence.json"
        for name, passed in (("networks that Docker still shows", 11), ("a story without states", 0)):
            check, request, change = BROKEN[name]
            found = evidence()
            change(runs_of(found, request)[0]["datasets"])
            with self.subTest(story=name):
                code, out, err = self.run_it(target, return_value=measured_again(found))
                self.assertEqual((code, out.count("PASS")), (1, passed))  # Nobody has judged the others if a story is not complete.
                self.assertIn(f"FAIL  {check.__name__}", out)
                self.assertRegex(err, "incident=state, .*own_state")
                self.assertFalse(target.exists())
        code, out, _ = self.run_it(target, return_value=measured_again(evidence()))
        self.assertEqual((code, out.count("PASS"), out.count("FAIL")), (0, 12, 0))
        self.assertIn("Verified 23 clusters", out)
        acceptance.validate_evidence(json.loads(target.read_text()))

    def test_whatever_stops_the_command_is_one_sentence(self):
        for error, words in ((RuntimeError("The cluster did not get ready."), "The check could not finish. The cluster did not get ready."),
                             (KeyError("seen"), "a story published something else. KeyError: 'seen'")):
            code, _, _ = self.run_it("nowhere", side_effect=error)
            self.assertIn(words, code)


class RecordTest(unittest.TestCase):
    """Play the plan in pretended clusters, as the command does in real ones."""

    def setUp(self):
        self.enterContext(patch("workspace_runner.container.remove", removed))
        self.root = self.enterContext(tempfile.TemporaryDirectory())

    def test_stories_side_by_side_are_the_same_as_one_after_another(self):
        plan = {"stories": acceptance.PLAN["stories"][:4], "days": acceptance.PLAN["days"]}
        with pretended() as opened:
            found = [acceptance.record(f"{self.root}/{number}", plan=plan, parallel=number) for number in (1, 3)]
        self.assertEqual(len(opened), 12)
        self.assertTrue(all(machine.closed for machine in opened))
        self.assertEqual(*([run["attempt"]["manifest"]["output"]["digest"] for part in plan for run in one[part]] for one in found))
        self.assertEqual({run["attempt"]["manifest"]["project_id"] for part in plan for run in found[1][part]}, {f"cluster-{number}" for number in range(6)})
        self.assertEqual(found[0], acceptance.sealed(found[0]))
        self.assertEqual([one for one in complaints(found[0]) if one != SAME.__name__], [])

    def test_a_story_that_fails_ends_the_recording_with_its_reason(self):
        full = {"terraform": {"code": 1, "out": "╷\n│ Error: the disk is full\n╵"}}
        with pretended(broken=full), self.assertRaisesRegex(RuntimeError, "the disk is full"):
            acceptance.record(self.root, plan={"stories": [OWN, SLIP]}, parallel=1)

    def test_a_stopped_check_plays_no_more_stories(self):
        """Ctrl+C reaches the thread that waits. The story that is playing has to end, and no other one may begin."""
        began = []

        def play(store_id, run_id, payload, limits, cancel, on_line):
            began.append(run_id)
            while not cancel.is_set():
                time.sleep(0.01)
            return container.Outcome("cancelled")

        def interrupted(*_, **__):
            while not began:
                time.sleep(0.01)
            raise KeyboardInterrupt

        with patch.object(acceptance, "wait", interrupted), self.assertRaises(KeyboardInterrupt):
            acceptance.record(self.root, play, {"stories": [OWN, SLIP, OWN]}, parallel=1)
        self.assertEqual(len(began), 1)

    def test_ctrl_c_while_the_stories_are_handed_out_stops_them_as_well(self):
        began, real = [], acceptance.ThreadPoolExecutor.submit

        def play(store_id, run_id, payload, limits, cancel, on_line):
            began.append(run_id)
            while not cancel.is_set():
                time.sleep(0.01)
            return container.Outcome("cancelled")

        def submit(pool, *arguments):
            if began:
                raise KeyboardInterrupt
            future = real(pool, *arguments)
            while not began:
                time.sleep(0.01)
            return future

        with patch.object(acceptance.ThreadPoolExecutor, "submit", submit), self.assertRaises(KeyboardInterrupt):
            acceptance.record(self.root, play, {"stories": [OWN, SLIP, OWN]}, parallel=1)
        self.assertEqual(len(began), 1)

    def test_the_memory_of_docker_decides_how_many_run_side_by_side(self):
        for memory, lanes in ((1.9, 1), (3, 1), (6, 2), (7.7, 2), (9, 3), (64, 3)):
            with self.subTest(memory=memory), patch.object(acceptance, "docker", return_value=f"{int(memory * 1024 ** 3)}\n"):
                self.assertEqual(acceptance.lanes(), lanes)


if __name__ == "__main__":
    unittest.main()
