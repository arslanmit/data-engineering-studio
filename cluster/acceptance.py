"""Reproduce the S5 acceptance check in real clusters and write its evidence.

Run from the repository root:
    python -m cluster.acceptance --output cluster-evidence.json

The checks read recorded stories, so the site build and the tests repeat them on the published evidence. They never believe
Terraform. The witnesses are the API of the cluster, its audit log, the folder on its disk, the list of Docker, and a
prediction on paper for each step of each story.
"""

import argparse
import contextlib
import functools
import itertools
import json
import queue
import re
import signal
import sys
import tempfile
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cluster import lab, runner
from cluster.judge import in_room, judge, wanted
from cluster.lab import SAFE
from cluster.machine import DESK_MB, NODE, NODE_MB, PAUSE, TOOLS, WORKER, Broken, bury, docker
from cluster.paper import ENVIRONMENTS, FOREIGN, GREEDY, OPEN, THIEF, difference
from workspace_runner import runs
from workspace_runner.acceptance import TIDY, brief, require
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import canonical, digest, files_digest, rows_digest, utc_now, validate
from workspace_runner.store import Workspace, source_digests

RECORD = "python -m cluster.acceptance --output docs/evidence/cluster.json"
# What each story must end with. The names are those of judge().
ENDS = {
    "state": {("own_state", False): "both", ("own_state", True): "refused", ("workspaces", False): "both", ("workspaces", True): "lost",
              ("one_state", False): "lost", ("one_state", True): "lost"},
    "theft": {("none",): "nothing", ("edit",): "staging", ("cluster_admin",): "everything"},
    "restart": {(ledger, how): "kept" if ledger == "volume" or ledger == "empty_dir" and how != "pod" else "lost"
                for ledger in ("volume", "empty_dir", "container") for how in ("process", "pod", "computer")},
    "teardown": {("destroy",): "clean", ("by_hand",): "rest", ("empty_state",): "all"},
}
PLAN = {"stories": [{"incident": incident, **dict(zip(lab.BELONGS[incident], choice))} for incident, ends in ENDS.items() for choice in ends],
        "days": [{"incident": "day"}, {"incident": "day"}]}
CLUSTERS = sum(map(len, PLAN.values()))
WORKSPACE_GB = 3  # Docker needs about so much memory for each cluster beside others. With less, one follows the other.
RIGHTS = {"rewards": {"configmaps": ("create", "delete", "get", "patch"), "secrets": ("create", "delete", "get", "patch"),
                      "persistentvolumeclaims": ("create", "delete", "get"), "apps/deployments": ("create", "delete", "get", "patch")},
          "state": {"secrets": ("create", "get", "list", "update"), "coordination.k8s.io/leases": ("create", "get", "update")}}
# Each table and the fields of its rows. A row with fewer or more of them could hide something.
FIELDS = {"steps": {"step", "event", "who", "environment", "folder", "workspace", "planned", "done", "status", "said"},
          "seen": {"step", "environment", "objects", "awards", "disk", "worker", "pods", "left"}, "platform": {"step", "changed", "objects", "bindings"},
          "states": {"step", "room", "name", "line", "version", "holds", "passwords"},
          "rights": {"who", "room", "resource", "verb", "name", "granted", "used", "refused"}, "rest": {"objects_before", "missing", "new"},
          "cluster": {"kubernetes", "terraform", "provider", "node", "worker", "pause", "tools", "node_mb", "desk_mb", "left"}}
VERSIONS = {"kubernetes": NODE.split(":")[1].split("@")[0].replace("-", "+"), "terraform": "1.17.3", "provider": "3.6.0"}
# What no manifest names: the director, the judges and the recipe of the tools.
HOST_DIGEST = files_digest({path.relative_to(Path(__file__).parent).as_posix(): digest(path.read_bytes()) for path in [
    *Path(__file__).parent.glob("[!.]*.py"), *(path for path in (Path(__file__).parent / "images/tools").iterdir() if path.is_file())]})
project_files = functools.cache(lab.project_files)


# Recording

def settings_of(request):
    return {**json.loads(project_files()["parameters.json"]), **SAFE, **request}


def lanes():
    """Say how many clusters fit beside each other."""
    memory = int(docker("info", "--format", "{{.MemTotal}}").strip()) / 1024 ** 3
    return max(1, min(3, int(memory / WORKSPACE_GB)))


def record(root, play=runner.run, plan=PLAN, files=None, parallel=None, tell=lambda request, seconds: None):
    """Perform a plan. Each story gets a cluster and a project of its own."""
    parallel, numbers, files, cancel = parallel or lanes(), itertools.count(), files or project_files(), runs.Cancellation()
    free = queue.SimpleQueue()
    for lane in range(parallel):
        free.put(Path(root) / f"lane-{lane}")

    def task(request):
        lane, began = free.get(), time.monotonic()
        try:
            project = Workspace(lane).create(f"cluster-{next(numbers)}", files, runner.LIMITS)
            project.write("parameters.json", parameters_file(**settings_of(request)))
            attempt = require(runs.execute(project, runner=play, cancel=cancel))
            tell(request, time.monotonic() - began)
            return {"request": request, "attempt": brief(attempt), "datasets": project.snapshot()[2]}
        finally:
            free.put(lane)

    with ThreadPoolExecutor(parallel) as pool:
        started, done = {name: [] for name in PLAN}, set()
        try:
            for name, futures in started.items():
                futures.extend(pool.submit(task, request) for request in plan.get(name, []))
            done, _ = wait(itertools.chain.from_iterable(started.values()), return_when=FIRST_EXCEPTION)
        finally:  # One failed story is enough to know that the check cannot finish. Ctrl+C ends here as well.
            every_one = [*itertools.chain.from_iterable(started.values())]
            if len(done) < len(every_one) or not done:
                cancel.set()
                for future in every_one:
                    future.cancel()
        for future in done:
            future.result()
        parts = {name: [future.result() for future in futures] for name, futures in started.items()}
    return sealed({"kind": "recorded_local_execution", "generated_utc": utc_now(), "host": {"code": HOST_DIGEST}, **parts})


def file_of(rows):
    """Return the file that the workspace has written for a list of rows."""
    return "".join(canonical(row) + "\n" for row in rows).encode("ascii")


def sealed(evidence):
    """Add a digest of everything. It reveals an edit by hand or a bad merge, but it is no signature."""
    content = {name: value for name, value in evidence.items() if name != "digest"}
    return {**content, "digest": digest(canonical(content).encode("ascii"))}


# Reading the evidence

def named(request):
    return ", ".join(f"{name}={value}" for name, value in request.items())


def every(evidence):
    for part in PLAN:
        for run in evidence[part]:
            yield named(run["request"]), {**SAFE, **run["request"]}, run["datasets"]


def the_steps(rows, event, environment=None):
    return [row for row in rows["steps"] if row["event"] == event and environment in (None, row["environment"])]


def pictures(rows, environment):
    """Return what each step showed of one environment, in the order of the steps."""
    return [row for row in sorted(rows["seen"], key=lambda row: row["step"]) if row["environment"] == environment]


def whose(rows, room):
    """Return the state of one room after each step, without the name that Terraform gives it."""
    return {row["step"]: (row["version"], row["line"], sorted(row["holds"])) for row in rows["states"] if row["room"] == room}


def deliveries():
    return project_files()["input/deliveries.jsonl"].decode()


# Checks. Each one yields a sentence for every problem that it finds. The first one makes sure that the others see everything.

def every_story_is_complete(evidence):
    """Each story must show both environments after every step. Otherwise another check could pass by seeing less."""
    for name, request, rows in every(evidence):
        tables = {"steps", "seen", "states", "platform", "cluster"} | ({"doors"} if request["incident"] in ("theft", "day") else set()) | (
            {"rights", "rest"} if request["incident"] == "day" else set())
        if set(rows) != tables:
            yield f"{name}: the story holds other tables: {sorted(rows)}."
            continue
        if others := [table for table, fields in FIELDS.items() for row in rows.get(table, []) if set(row) != fields]:
            yield f"{name}: rows have other fields than their tables: {sorted(set(others))}."
            continue
        numbers = [row["step"] for row in rows["steps"]]
        if numbers != [*range(1, len(numbers) + 1)] or len(rows["cluster"]) != 1:
            yield f"{name}: a step or the description of the cluster is missing."
            continue
        if sorted((row["step"], row["environment"]) for row in rows["seen"]) != [(number, environment) for number in numbers for environment in ENVIRONMENTS]:
            yield f"{name}: nobody has looked at both environments after every step."
        if [row["step"] for row in rows["platform"]] != numbers or not rows["platform"][0]["changed"] or any(
                (row[part] is not None) != row["changed"] for row in rows["platform"] for part in ("objects", "bindings")):
            yield f"{name}: nobody has looked at the platform after every step."
        found = rows["cluster"][0]
        if {key: found[key] for key in VERSIONS} != VERSIONS or [found["node"], found["worker"], found["pause"]] != [NODE, WORKER, PAUSE] or [
                found["node_mb"], found["desk_mb"]] != [NODE_MB, DESK_MB] or not found["tools"].startswith(f"{TOOLS}@sha256:"):
            yield f"{name}: the cluster was built from something else: {found}."


def every_story_goes_as_predicted(evidence):
    """Safe and unsafe designs must do in each step what theory says. Otherwise nobody could trust the comparison."""
    for name, request, rows in every(evidence):
        for problem in difference(rows, request, wanted(deliveries())):
            yield f"{name}: {problem}."
        if request["incident"] != "day":
            choice = tuple(request[decision] for decision in lab.BELONGS[request["incident"]])
            found = judge(request, rows, deliveries())["found"]
            if found != ENDS[request["incident"]][choice]:
                yield f"{name}: the story ends with {found!r}."


def is_safe(request):
    return all(request[name] == safe or name in ("slip", "restart") for name, safe in SAFE.items())


def production_never_notices(evidence):
    """With the safe design, nothing that happens to staging may touch production: no object, no worker, no award."""
    for name, request, rows in every(evidence):
        if not is_safe(request):
            continue
        built = the_steps(rows, "build", "production")[0]["step"]
        end = the_steps(rows, "destroy", "production")[0]["step"] if request["incident"] == "day" else len(rows["steps"]) + 1
        seen = [picture for picture in pictures(rows, "production") if built <= picture["step"] < end]
        if any(in_room(picture) != in_room(seen[0]) for picture in seen):
            yield f"{name}: an object of production is another one than before."
        # A new program and a power cut reach production as well, and it has to come back each time.
        own = {step["step"] for step in rows["steps"] if step["event"] == "change" and step["environment"] == "production" or step["event"] == "stop_computer"}
        for before, after in itertools.pairwise(seen):
            if before["worker"] != after["worker"] and after["step"] not in own or not after["worker"]:
                yield f"{name}, step {after['step']}: the worker of production changed."
        if sorted(award["event_id"] for award in seen[-1]["awards"]) != ["A", "B", "C"] or sum(award["points"] for award in seen[-1]["awards"]) != 25:
            yield f"{name}: production ends with {seen[-1]['awards']}."


def states_never_meet(evidence):
    """No object may stand in two states, and no work on one state may move the other one."""
    for name, request, rows in every(evidence):
        if request["state"] != "own_state":
            continue
        for number in range(1, len(rows["steps"]) + 1):
            holds = [canonical(thing) for row in rows["states"] if row["step"] == number for thing in row["holds"]]
            if len(holds) != len(set(holds)):
                yield f"{name}, step {number}: two states hold the same object."
        for own, other in (ENVIRONMENTS, ENVIRONMENTS[::-1]):
            state = whose(rows, f"state-{own}")
            for step in rows["steps"]:
                if step["who"] == other and step["step"] - 1 in state and state.get(step["step"]) != state[step["step"] - 1]:
                    yield f"{name}, step {step['step']}: the work on {other} moved the state of {own}."
        for step in the_steps(rows, "build", "staging"):
            reason = ("secrets", "forbidden", 'User "system:serviceaccount:deployer-staging:deployer" cannot', 'in the namespace "state-production"')
            if request["slip"] and (step["status"] != 1 or any(part not in step["said"] for part in reason)):
                yield f"{name}: the key of staging was not refused in the folder of production: {step['said']}"


def lock_stops_only_its_own_state(evidence):
    for name, _, rows in every({"stories": [], "days": evidence["days"]}):
        question, second = the_steps(rows, "question")[0], the_steps(rows, "second_try")[0]
        staging, production = the_steps(rows, "change", "staging")[0], the_steps(rows, "change", "production")[0]
        if second["status"] != 1 or not second["said"].startswith("Error: Error acquiring the state lock"):
            yield f"{name}: a second Terraform was not stopped by the lock: {second['said']}"
        if not question["step"] < second["step"] < staging["step"] < production["step"] or staging["status"] or production["status"]:
            yield f"{name}: staging could not go on while production was locked."


def rights_are_enough_and_none_is_spare(evidence):
    """Compare what the API grants with what the audit log shows as used, over a whole life of both environments.

    A project may limit a right to the name of an object. This is stricter, so it passes as long as somebody uses each of the names.
    """
    for name, _, rows in every({"stories": [], "days": evidence["days"]}):
        needed = {(environment, f"{kind}-{environment}", resource, verb) for environment in ENVIRONMENTS for kind, rights in RIGHTS.items()
                  for resource, verbs in rights.items() for verb in verbs}
        for way in ("granted", "used"):
            found = {(row["who"], row["room"], row["resource"], row["verb"]) for row in rows["rights"] if row[way]}
            if found != needed:
                yield f"{name}: other rights were {way} than needed: {sorted(found ^ needed)[:6]}."
        known = [(row["who"], row["room"], row["resource"], row["verb"], row["name"]) for row in rows["rights"]]
        if spare := [right for right, row in zip(known, rows["rights"]) if row["granted"] != row["used"]]:
            yield f"{name}: nobody has used what was granted, or somebody has used what was not: {spare[:6]}."
        if len(known) != len(set(known)):
            yield f"{name}: the same right stands in two rows."
        if refused := [row for row in rows["rights"] if row["refused"]]:
            yield f"{name}: somebody has asked for more than the rights allow: {refused[:3]}."


def nobody_opens_a_foreign_door(evidence):
    """Every door must be a real one, which the administrator can open, and closed for everybody else."""
    for name, _, rows in every({"stories": [], "days": evidence["days"]}):
        found = {}
        for row in rows["doors"]:
            if row["who"] != "thief":
                found.setdefault(row["door"], []).append((row["who"], row["status"], row.get("reason")))
        for own, other in (ENVIRONMENTS, ENVIRONMENTS[::-1]):
            for door in (text.format(own=own, other=other) for text in FOREIGN):
                seen = found.pop(door, [])
                others, master = [row for row in seen if row[0] != "administrator"], [status for who, status, _ in seen if who == "administrator"]
                if sorted(others, key=str) != sorted([(own, 403, None), (f"worker of {own}", 403, None), ("nobody", 401, None)], key=str):
                    yield f"{name}: somebody else could {door}, or nobody has tried: {others}."
                if master not in ([200], [201]):
                    yield f"{name}: nobody at all can {door}, so a refusal says nothing: {master}."
        for door in (text.format(own=own) for own in ENVIRONMENTS for text in GREEDY):
            if (seen := found.pop(door, [])) != [("administrator", 403, "PodSecurity")]:
                yield f"{name}: the rooms of the workers did not refuse to {door}: {seen}."
        if found:
            yield f"{name}: other doors were tried: {sorted(found)}."


def thief_reaches_what_the_worker_may(evidence):
    for name, request, rows in every(evidence):
        tried = [row for row in rows.get("doors", []) if row["who"] == "thief"]
        if request["incident"] not in ("theft", "day"):
            continue
        if [row["door"] for row in tried] != list(THIEF):
            yield f"{name}: the thief tried other doors."
        opened = tuple(row["door"] for row in tried if 200 <= row["status"] < 300)
        if opened != OPEN[request["rights"]]:
            yield f"{name}: the thief opened {opened}."
        if {row["key"] for row in tried} != {request["rights"] != "none"}:
            yield f"{name}: the worker holds a key that it does not need, or lacks one that the design gives it."
        # Without a key the API does not know who asks. With one it knows, and refuses.
        if any(row["status"] != (401 if request["rights"] == "none" else 403) for row in tried if row["door"] not in opened):
            yield f"{name}: a door was closed for another reason: {[(row['door'], row['status']) for row in tried]}."


def awards_survive_where_they_should(evidence):
    """Read each ledger directly after the restart, before any new delivery could hide a loss."""
    for name, request, rows in every(evidence):
        for step in rows["steps"]:
            if not step["event"].startswith("stop_"):
                continue
            how, before, after = step["event"][5:], *(pictures(rows, "staging")[number] for number in (step["step"] - 2, step["step"] - 1))
            kept = request["ledger"] == "volume" or request["ledger"] == "empty_dir" and how != "pod"
            if len(before["awards"]) != 2 or after["awards"] != (before["awards"] if kept else []):
                yield f"{name}, {step['event']}: the ledger showed {before['awards']} before and {after['awards']} after."
            changed = {"process": ("starts", 137), "pod": ("pod", None), "computer": ("starts", 255)}[how]
            if after["worker"][changed[0]] != before["worker"][changed[0]] + 1 or after["worker"]["ended"] != changed[1]:
                yield f"{name}, {step['event']}: the worker did not stop as told: {before['worker']}, {after['worker']}."


def teardown_leaves_nothing_behind(evidence):
    """Terraform reports success in each story. Only the cluster shows what is really left."""
    for name, request, rows in every(evidence):
        if request["incident"] == "day":
            for environment in ENVIRONMENTS:
                end = pictures(rows, environment)[-1]
                if end["objects"] or end["disk"] is not None or end["worker"]:
                    yield f"{name}: something of {environment} is left: {end}."
            if [(row["missing"], row["new"]) for row in rows["rest"]] != [([], [])] or rows["states"] and rows["states"][-1]["step"] == len(rows["steps"]):
                yield f"{name}: the cluster is not as empty as it was at first: {rows['rest']}."
        if request["incident"] != "teardown":
            continue
        end = pictures(rows, "staging")[-1]
        left = {kind for kind, _, _ in in_room(end)}
        said = [step["said"] for step in the_steps(rows, "destroy", "staging")]
        ends = {"destroy": (set(), ["Destroy complete! Resources: 4 destroyed."]),
                "by_hand": ({"ConfigMap", "Secret", "PersistentVolumeClaim", "PersistentVolume"}, []),
                "empty_state": ({"ConfigMap", "Secret", "PersistentVolumeClaim", "PersistentVolume", "Deployment"}, ["Destroy complete! Resources: 0 destroyed."])}
        if (left, said) != ends[request["teardown"]] or (end["disk"] is None) != (request["teardown"] == "destroy"):
            yield f"{name}: {sorted(left)} are left after {said}."


def nothing_of_a_cluster_is_left(evidence):
    for name, _, rows in every(evidence):
        if rows["cluster"][0]["left"] != {"containers": 0, "networks": 0, "volumes": 0, "volumes_before": 4}:
            yield f"{name}: Docker still shows a part of the cluster: {rows['cluster'][0]['left']}."


def same_choices_give_the_same_rows(evidence):
    """Every story builds its own cluster. Two of them with the same choices must not differ in a single byte."""
    digests = {run["attempt"]["manifest"]["output"]["digest"] for run in evidence["days"]}
    if len(digests) != 1 or len(evidence["days"]) < 2:
        yield "Two days with the same choices published different rows."


CHECKS = {
    every_story_is_complete: "Every story shows both environments after every step, in a cluster from pinned images",
    states_never_meet: "Each environment has its own state, and work on one never moves the other",
    lock_stops_only_its_own_state: "A lock stops a second Terraform on the same state and nobody else",
    rights_are_enough_and_none_is_spare: "The audit log shows each granted right in use, and no use without a right",
    nobody_opens_a_foreign_door: "Keys of one environment open no door of the other, and nobody starts a pod as root",
    thief_reaches_what_the_worker_may: "A thief inside the worker opens no door, unless the design gives the worker a key",
    awards_survive_where_they_should: "Awards on the disk survive the end of a process, of a pod and of the computer",
    teardown_leaves_nothing_behind: "A teardown leaves nothing behind, and an empty state removes nothing",
    production_never_notices: "Production keeps its objects, its worker and all 25 points in every story of the safe design",
    every_story_goes_as_predicted: "All stories go as predicted on paper, step by step",
    same_choices_give_the_same_rows: "Two clusters with the same choices publish the same rows",
    nothing_of_a_cluster_is_left: "Docker shows no container, network or disk of any cluster afterwards",
}


def assess(evidence):
    """Return the problems that each check finds. Nobody can judge a story that is not complete, so then only the first one speaks."""
    if missing := list(every_story_is_complete(evidence)):
        return {every_story_is_complete.__name__: missing}
    return {check.__name__: list(check(evidence)) for check in CHECKS}


def moment(text, form="%Y-%m-%dT%H:%M:%S.%fZ"):
    """Read a time in the form that the runner writes. Raise a ValueError if there is no such time."""
    found = datetime.strptime(str(text), form)
    if found.strftime(form) != text:
        raise ValueError(f"{text} is no time of the runner.")
    return found


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    if evidence.get("kind") != "recorded_local_execution" or canonical({name: [run["request"] for run in evidence.get(name, [])] for name in PLAN}) != canonical(PLAN):
        raise ValueError("Incomplete cluster evidence")
    if evidence.keys() != {"kind", "generated_utc", "host", "digest", *PLAN} or evidence["host"].keys() != {"code"} or any(
            run.keys() != {"request", "attempt", "datasets"} for name in PLAN for run in evidence[name]):
        raise ValueError("The cluster evidence has other fields than a recording has")
    if evidence != sealed(evidence):
        raise ValueError("Somebody edited the recorded cluster evidence")
    if evidence["host"]["code"] != HOST_DIGEST:
        raise ValueError(f"Older code recorded or judged the cluster evidence. Record it again: {RECORD}")
    data, code = source_digests(project_files())
    run_ids, projects, places, spans, now = set(), set(), set(), [], moment(evidence["generated_utc"])
    for name in PLAN:
        for run in evidence[name]:
            attempt, request = run["attempt"], run["request"]
            if attempt.keys() != {"manifest", "reason", "cleanup"}:
                raise ValueError(f"A recorded story has other fields than a run has: {request}")
            manifest, settings = validate(attempt["manifest"]), settings_of(request)
            if manifest["code"]["runner_digest"] != runs.RUNNER_DIGEST or manifest["code"]["digest"] != code or manifest["input"]["files"] != data:
                raise ValueError(f"Cluster evidence describes older code or input. Record it again: {RECORD}")
            if canonical(attempt["cleanup"]) != canonical(TIDY):
                raise ValueError("A recorded cluster was not cleaned up")
            if (canonical([manifest["seed"], manifest["parameters"]]) != canonical([settings.pop("seed"), settings])
                    or manifest["status"] != "succeeded" or attempt["reason"] is not None):
                raise ValueError(f"A manifest does not belong to its request: {request}")
            created, started, finished = (moment(manifest["timestamps"][field]) for field in ("created", "started", "finished"))
            said = moment(manifest["run_id"].split("-")[1], "%Y%m%dT%H%M%S%fZ")  # The ID carries the time as well.
            if not said <= created <= said + timedelta(seconds=5) or not created <= started <= finished:
                raise ValueError(f"The times of a recorded story do not fit together: {request}")
            files = {f"{dataset}/part-00000.jsonl": {"rows": len(rows), "sha256": digest(file_of(rows))} for dataset, rows in run["datasets"].items()}
            if manifest["output"] != {"digest": rows_digest(run["datasets"]), "files": files}:
                raise ValueError(f"Recorded rows were changed: {request}")
            spans.append((created, finished))
            run_ids.add(manifest["run_id"])
            projects.add(manifest["project_id"])
            places.add(canonical([manifest["code"], manifest["dependencies"], manifest["limits"], run["datasets"]["cluster"][0]["tools"]]))
    busy = min(spans)[0]
    for created, finished in [*sorted(spans), (now, now)]:  # The runs of one recording follow each other without a pause.
        if created > busy + timedelta(minutes=2) or finished > now:
            raise ValueError("The recorded stories do not come from one recording")
        busy = max(busy, finished)
    if now > datetime.now(UTC).replace(tzinfo=None):
        raise ValueError("The cluster evidence comes from the future")
    if len(run_ids) != CLUSTERS or projects != {f"cluster-{number}" for number in range(CLUSTERS)}:
        raise ValueError("One recorded run stands for several requests")
    if len(places) != 1 or manifest["dependencies"]["image"] != WORKER or manifest["limits"] != runner.LIMITS or manifest["code"]["revision"] is None or not re.fullmatch(
            re.escape(TOOLS) + "@sha256:[0-9a-f]{64}", run["datasets"]["cluster"][0]["tools"]):
        raise ValueError("The recorded stories did not share one commit, one computer, their images and their limits")
    for name, problems in assess(evidence).items():
        if problems:
            raise ValueError(f"Cluster evidence fails {name}: {problems[0]}")
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started, asked = time.monotonic(), []

    def stop(*_):
        """Stop at the first signal. The removal of the clusters that follows must not be stopped by an impatient second one."""
        asked.append(True)
        if len(asked) == 1:
            raise KeyboardInterrupt
        print("The clusters are being removed. This can take a minute.", file=sys.stderr, flush=True)

    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(number) != signal.SIG_IGN:
            signal.signal(number, stop)
    if runs.identity()["revision"] is None:
        sys.exit("Run the check in a clone of the repository. Its evidence names the commit.")
    try:
        runner.images()
        with contextlib.suppress(Broken):
            bury()
        with tempfile.TemporaryDirectory(prefix="studio-clusters-") as root:
            evidence = record(root, tell=lambda request, seconds: print(f"      {seconds:5.1f} s  {named(request)}", flush=True))
        with contextlib.suppress(Broken):
            bury()  # A check that somebody killed shortly before this one is old enough by now.
        problems = assess(evidence)
        if not any(problems.values()):
            validate_evidence(evidence)
    except (RuntimeError, ValueError) as error:
        sys.exit(f"The check could not finish. {error}")
    except KeyboardInterrupt:
        sys.exit("Somebody stopped the check. Its clusters are removed.")
    except (LookupError, TypeError, ArithmeticError) as error:
        sys.exit(f"The check could not finish, because a story published something else. {type(error).__name__}: {error}")
    for name, found in problems.items():
        print(f"{'FAIL' if found else 'PASS'}  {name}", flush=True)
        for problem in found[:3]:
            print(f"      {problem}", file=sys.stderr, flush=True)
    if any(problems.values()):
        sys.exit(1)
    print(f"Verified {CLUSTERS} clusters in {time.monotonic() - started:.1f} s.")
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(evidence, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
