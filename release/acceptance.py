"""Reproduce the S4 acceptance check with real containers and write its evidence.

Run from the repository root:
    python -m release.acceptance --output release-evidence.json

The checks read recorded runs, so the site build and the tests repeat them on the published evidence. They ignore what
the release program says about itself, except for the names in a refusal, which must be those of what is wrong. The
witnesses are a reader in a process of its own, Python's announcements of every change of the file system, the
supervisor that sees how a process ended, and the host, which works out the right tables from the raw pages.
"""

import argparse
import functools
import itertools
import json
import queue
import re
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from hashlib import sha256
from pathlib import Path

from release import lab
from release.lab import DESIGNS, FAULTS
from release.reconcile import CHANGED, INCOMPLETE, MIXTURE, MOMENTS, NOTHING, POINTER_FIELDS, WINDOW_1, WINDOW_2
from release.reconcile import contents_of, described, files_in, follows, judge, texts_of
from release.recorded import REFUSED, WAREHOUSE_BUILDS, differ, outcomes, unbuilt, unfounded
from warehouse import acceptance as warehouse
from warehouse.lab import LIMITS, PAGES, TABLES, read_lines, states
from workspace_runner import container, runs
from workspace_runner.acceptance import TIDY, brief, require
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import MANIFEST_VERSION, TIMESTAMP, canonical, digest, files_digest, rows_digest
from workspace_runner.manifest import utc_now, validate
from workspace_runner.store import DEFAULT_LIMITS, Workspace, source_digests

RECORD = "python -m release.acceptance --output docs/evidence/release.json"
SAFE = {"window_check": "source_note", "artifact_check": "approved_digest", "switch": "pointer",
        "restore": "kept_artifact"}
CALM = dict.fromkeys(FAULTS, False)
# The predictions below rest on these settings. A new default in parameters.json must not change them.
SETTINGS = {"seed": 42, "mode": "story", **CALM, **SAFE, "changed_load": False, "changed_previous": False}
CASES = [dict(zip(FAULTS, values)) for values in itertools.product((False, True), repeat=len(FAULTS))]
PLAN = {
    "designs": [{"mode": "every_fault", **dict(zip(DESIGNS, values))}
                for values in itertools.product(*DESIGNS.values())],
    "maps": [{"mode": "crash_map", "switch": switch} for switch in DESIGNS["switch"]],
    "damages": [{"mode": "every_damage"}],
    "returns": [{"mode": "every_return"}],
    "retries": [{"mode": "every_retry"}],
    "loads": [{"mode": "every_load"}, {"mode": "every_load", "window_check": "last_load"}],
    "errors": [{"mode": "error_map", "switch": "pointer"}],
    "stories": [dict.fromkeys(FAULTS, True), {"changed_load": True}, {"changed_previous": True}],
    "warehouse": [{}],
}
PARALLEL = 4
MAP_LIMITS = {**DEFAULT_LIMITS, "cpu_percent": 200, "timeout_seconds": 120}
KILLED, CUT_OFF = -9, -25  # SIGKILL from the supervisor, and SIGXFSZ from the system in the middle of a write
FAILED = 1  # what a program ends with after an error that it does not refuse by name
BUILDS, NOTES, TABLE_ROWS = "input/builds.jsonl", "input/windows.jsonl", "input/tables.jsonl"
PHASES = {"window_1": ("prepare", "publish"), "window_2": ("prepare", "publish"), "repair": ("prepare", "publish"),
          "restore": ("restore",), "after_restore": ("publish",), "withdraw_4": ("restore",),
          "withdraw_5": ("restore",)}
# Every change that somebody tries on an artifact. A refusal must name the file, and a manifest that has changed too.
TABLE_FILES = [f"{name}.jsonl" for name in ("dim_player", "dim_date", "fct_award", "quarantine", "team_points")]
DAMAGES = [*((file.removesuffix(".jsonl"), file) for file in TABLE_FILES), ("manifest", "manifest.json"),
           *(("lost", file) for file in (*TABLE_FILES, "manifest.json")), ("folder", "notes"),
           ("additional", "unknown.txt"), ("lost", "ledger"), ("ledger", "ledger"), ("edited", "ledger"),
           *(("fitting", file) for file in TABLE_FILES), ("crlf", "fct_award.jsonl"), ("unended", "dim_player.jsonl"),
           ("reordered", "team_points.jsonl"), ("spaced", "dim_date.jsonl"), ("empty line", "quarantine.jsonl"),
           ("rewritten", "manifest.json"), ("rewritten", "ledger"),
           *((kind, "artifact") for kind in ("lost", "file", "dead link", "link")), ("folder", "team_points.jsonl"),
           ("link", "dim_date.jsonl"), ("link", "ledger")]
# Changes that hardly show, and what is wrong with a release that somebody must still be able to leave.
HIDDEN = [("in place", "dim_date.jsonl"), ("shuffled", "fct_award.jsonl"), ("repeated", "fct_award.jsonl"),
          ("stray", "fct_award.jsonl"), ("marked", "dim_player.jsonl"), ("fitting", "fct_award.jsonl"),
          ("other link", "artifact"), ("other link", "notes")]
LEFT = [("lost", "ledger"), ("ledger", "ledger"), ("lost", "artifact"), ("manifest", "manifest.json"),
        ("cut", "fct_award.jsonl")]
POINTER_DAMAGES = [*((kind, None) for kind in ("null", "empty", "cut", "folder", "link", "dead link")),
                   *(("missing", name) for name in (*POINTER_FIELDS, "seal")),
                   *(("changed", name) for name in POINTER_FIELDS)]
CONTRADICTIONS = ["an award twice", "an award twice, also in its total",
                  "an event twice with other points, also in its total", "no player", "an award without its player",
                  "no total", "other points", "another number of awards"]
# The numbers of releases that are not the current one, for publish and for restore.
WRONG_NUMBERS = {"wrong_first": ((0, 1, 9), (None, 0, 1)), "wrong_next": ((None, 0, 2, 9), (None, 0, 1, 2, 9)),
                 "wrong_current": ((None, 1, 3, 9), (None, 1, 3, 9)),
                 "wrong_restored": ((None, 1, 2, 4, 9), (None, 1, 4, 9))}
# How the four loads of a window arrive: in all combinations, and each load alone without its last byte.
TRIALS = [*itertools.product(("whole", "missing", "edited"), repeat=4),
          *(tuple("cut" if place == cut else "whole" for place in range(4)) for cut in range(4))][1:]
# After the release of the window, one bad load at a time, and each delivery twice.
LATE_TRIALS = [trial for trial in TRIALS if trial.count("whole") == 3 and "cut" not in trial for _ in range(2)]
SHOWN = ("content", "manifest", "ledger", *POINTER_FIELDS)  # what a command that changes nothing must leave as it was
NO_FILES = sha256(b"{}").hexdigest()  # the content that a reader reports for an empty store
# What no manifest of this stage names: its checks, and the checks and tables of the older stages that they ask.
HOST_DIGEST = files_digest({"older stages": warehouse.HOST_DIGEST, **{
    path.name: digest(path.read_bytes()) for path in Path(__file__).parent.glob("[!.]*.py")}})
project_files = functools.cache(lab.project_files)  # The checks ask for it often. Nobody may change it.


# Recording

def settings_of(request):
    return {**json.loads(project_files()["parameters.json"]), **SETTINGS, **request}


def limits_of(name, request):
    return LIMITS if name == "warehouse" else MAP_LIMITS if "mode" in request else DEFAULT_LIMITS


def record_run(create, request, runner, files):
    project = create(files, limits_of("", request))
    project.write("parameters.json", parameters_file(**settings_of(request)))
    attempt = require(runs.execute(project, runner=runner))
    return {"request": request, "attempt": brief(attempt), "datasets": project.snapshot()[2]}


def warehouse_files():
    """Take the project of the warehouse stage as it is, but let it perform the builds of this stage."""
    builds = [{"database": database, "first_load": first, "last_load": last}
              for database, first, last, _ in WAREHOUSE_BUILDS]
    return {**warehouse.project_files(), BUILDS: "".join(canonical(build) + "\n" for build in builds).encode()}


def record_warehouse(create, request, runner, files):
    project = create(warehouse_files(), LIMITS)
    project.write("parameters.json", parameters_file(**warehouse.settings_of(request)))
    attempt = require(runs.execute(project, runner=runner))
    return {"request": request, "attempt": brief(attempt), "datasets": project.snapshot()[2]}


def tables_file(datasets):
    """Write the tables after each build in one order, without the number of the build that wrote a row."""
    return "".join(line + "\n" for step, state in states(datasets).items() for name in TABLES for line in sorted(
        canonical({"step": step, "table": name, "row": {key: value for key, value in row.items() if key != "build"}})
        for row in state[name])).encode()


RECORDERS = {"warehouse": record_warehouse}


def record(root, runner=None, plan=PLAN, files=None):
    """Perform a plan. Requests that run at the same time never share a workspace. dbt runs before the others, alone."""
    lanes, numbers, files = queue.SimpleQueue(), itertools.count(), files or project_files()
    for lane in range(PARALLEL):
        lanes.put(Path(root) / f"lane-{lane}")

    def task(name, request):
        lane = lanes.get()
        try:
            def create(files, limits):
                return Workspace(lane).create(f"release-{next(numbers)}", files, limits)

            return RECORDERS.get(name, record_run)(create, request, runner, files)
        finally:
            lanes.put(lane)

    alone = [task("warehouse", request) for request in plan.get("warehouse", [])]
    with ThreadPoolExecutor(PARALLEL) as pool:
        started = {name: [pool.submit(task, name, request) for request in plan.get(name, [])]
                   for name in PLAN if name != "warehouse"}
        done, pending = wait(itertools.chain.from_iterable(started.values()), return_when=FIRST_EXCEPTION)
        for future in pending:
            future.cancel()  # One failed run is enough to know that the check cannot finish.
        for future in done:
            future.result()
        parts = {name: [future.result() for future in futures] for name, futures in started.items()}
    return sealed(pack({"kind": "recorded_local_execution", "generated_utc": utc_now(), "host": {"code": HOST_DIGEST},
                        **parts, "warehouse": alone}))


TOLD = ("reason", "cleanup")  # what a recorded attempt says beside its manifest
APART = ("case", "step")  # what differs between two rows that say the same


def pack(evidence):
    """Store each row once and refer to it by its number, because the runs have most of their rows in common."""
    pool = {}

    def shorten(row):
        rest = {name: value for name, value in row.items() if name not in APART}
        apart = [row.get(name) for name in APART] if "step" in row else []
        return [pool.setdefault(canonical(rest), len(pool)), *apart]

    def runs_of(name):
        return [{**run, "datasets": {dataset: list(map(shorten, rows)) for dataset, rows in run["datasets"].items()}}
                for run in evidence[name]]

    packed = {name: runs_of(name) for name in PLAN if name != "warehouse"}
    return {**evidence, **packed, "rows": list(map(json.loads, pool))}


def unpack(evidence):
    def row(number, case=None, step=None):
        apart = {name: value for name, value in zip(APART, (case, step)) if value is not None}
        return {**apart, **json.loads(rows[number])}  # Every row is a copy of its own.

    rows = list(map(json.dumps, evidence["rows"]))
    unpacked = {name: [{**run, "datasets": {dataset: [row(*entry) for entry in entries]
                                            for dataset, entries in run["datasets"].items()}} for run in evidence[name]]
                for name in PLAN if name != "warehouse"}
    return {name: value for name, value in {**evidence, **unpacked}.items() if name != "rows"}


def sealed(evidence):
    """Add a digest of everything. It reveals an edit by hand or a bad merge.

    It is no signature, so it cannot stop somebody who computes it again.
    """
    content = {name: value for name, value in evidence.items() if name != "digest"}
    return {**content, "digest": digest(canonical(content).encode("ascii"))}


# Reading the witnesses

class Story:
    """One release story: what the readers saw after each command, and what the supervisor noted."""

    def __init__(self, request, seen, views, timeline, datasets):
        self.request, self.timeline, self.datasets = {**SETTINGS, **request}, timeline, datasets
        self.steps = [{**step, "view": view} for step, view in zip(seen, views)]
        unsafe = [self.request[name] for name in DESIGNS if self.request[name] != SAFE[name]]
        faults = [name for name, value in self.request.items() if value is True]
        self.name = f"{', '.join(unsafe) or 'safe'} ({', '.join(faults) or 'no fault'})"

    def phase(self, name, command=None):
        return [step for step in self.steps if step["phase"] == name and command in (None, step["command"])]

    def events(self, event, **facts):
        return [entry for entry in self.timeline if entry["event"] == event and facts.items() <= entry.items()]

    def named(self, step):
        """Return the names in the refusal of a command. Its text is for people, so nobody judges the words."""
        return {name for entry in self.events("refused", actor="supervisor", step=step["step"])
                for name in entry["names"]}

    def before(self, step):
        """Return what the readers saw before a command. A damaged pointer does not count, because it was put back."""
        earlier = [other for other in self.steps
                   if other["step"] < step["step"] and not other["phase"].startswith("pointer_")]
        return earlier[-1] if earlier else {"view": NOTHING, **dict.fromkeys(SHOWN), "content": NO_FILES}

    def touched(self, step, *folders):
        """List the changes that a command announced inside some folders of the store."""
        return [path for entry in self.events("change", step=step["step"]) for path in entry["paths"]
                if path.startswith(tuple(f"{folder}/" for folder in folders))]

    @property
    def safe(self):
        return SAFE.items() <= self.request.items()


def witnessed(datasets):
    """Leave out what the release program says about itself, whatever it calls it."""
    return [entry for entry in datasets["timeline"] if entry["actor"] != "release"]


def stories(evidence, **wanted):
    """Tell each story apart, also those that share a run."""
    found = []
    for run in [*evidence["designs"], *evidence["stories"]]:
        seen, timeline = run["datasets"]["seen"], witnessed(run["datasets"])
        views = judge(seen, contents_of(run["datasets"]))
        for case in dict.fromkeys(step.get("case") for step in seen):
            chosen = [(step, view) for step, view in zip(seen, views) if step.get("case") == case]
            faults = CASES[case - 1] if case else {}
            found.append(Story({**run["request"], **faults}, *zip(*chosen), [
                entry for entry in timeline if entry.get("case") == case], run["datasets"]))
    return [story for story in found if wanted.items() <= story.request.items()]


def told(evidence, name):
    """Return the runs that tell one long story each."""
    for run in evidence[name]:
        seen = run["datasets"]["seen"]
        yield Story(run["request"], seen, judge(seen, contents_of(run["datasets"])), witnessed(run["datasets"]),
                    run["datasets"])


def long_stories(evidence):
    return itertools.chain.from_iterable(told(evidence, name) for name in ("damages", "returns", "retries", "loads"))


def calm_stories(evidence):
    """Return what the runs with a map have performed without a kill. Each kill is compared with it."""
    return itertools.chain.from_iterable(told(evidence, name) for name in ("maps", "errors"))


def withstood(story, phase, command, release, view, window, damages=DAMAGES, tries=1):
    """Require that every change of the artifact of a window is refused by name, and that packaging again repairs it.

    The refused command must leave the changed artifact where it is, because readers may be using it. If somebody
    tries the command once more, it must be refused once more.
    """
    steps, size = story.phase(phase), tries + 1
    found = [(step["command"], step["status"], step["release"]) for step in steps]
    wanted = [*[(command, REFUSED, release)] * tries, ("prepare", 0, release)] * len(damages)
    for number, (step, right) in enumerate(itertools.zip_longest(found, wanted)):
        if step != right:
            yield f"{phase}: with the change {damages[min(number, len(wanted) - 1) // size]}, {step} is not {right}."
            return
    if not_changed(story, phase, damages, window):
        yield f"{phase}: nobody changed the artifact of window {window} in all ways."
        return
    for number, (kind, name) in enumerate(damages):
        *refusals, repaired = steps[number * size:(number + 1) * size]
        wrong = {*TABLE_FILES, "manifest.json"} if name == "artifact" else {name}
        right = [wrong | {"manifest.json"} if kind == "fitting" else wrong]
        if kind == "edited":
            right.append({"ledger", "fct_award.jsonl"})  # Both have changed. The manifest beside them can still tell.
        for refused in refusals:
            if story.named(refused) not in right:
                yield f"{phase}: the refusal of the change {kind!r} of {name} names {story.named(refused)}."
            if touched := story.touched(refused, "artifacts", "approved", "served"):
                yield f"{phase}: the command changed {touched[0]} before it refused the change {kind!r} of {name}."
        if repaired["view"] != view:
            yield f"{phase}: after the repair of {kind!r} of {name} the readers saw {repaired['view']}."


def not_changed(story, phase, damages, window):
    """Tell whether somebody made other changes than these to the artifact of a window."""
    artifact = next((step["digest"] for step in story.steps if step["window"] == window and not step["status"]), "")
    changes = story.events("changed", actor="somebody", phase=phase)
    return [(change["kind"], change["file"], change["artifact"]) for change in changes] != [
        (*damage, artifact[:12]) for damage in damages]


def left(story, phase, command, release, view, window):
    """Require that nobody has to stay with a damaged release. The next command leaves it, and packaging repairs it."""
    if not_changed(story, phase, LEFT, window):
        yield f"{phase}: nobody damaged the release of window {window} in all ways, so this proves nothing."
    found = [(step["command"], step["status"], step["view"], step["release"]) for step in story.phase(phase)]
    wanted = [(name, 0, view, release + 2 * number) for number in range(len(LEFT)) for name in (command, "prepare")]
    for step, right in itertools.zip_longest(found, wanted):
        if step != right:
            yield f"{phase}: a damaged release was not left as it must be: {step} is not {right}."
            return


def held(story, phase, *commands):
    """Require that each command refuses each damaged pointer, and changes nothing that readers or releases need."""
    changes, steps = story.events("changed", actor="somebody", phase=phase), story.phase(phase)
    wanted = [(*damage, command) for damage in POINTER_DAMAGES for command in commands]
    if ([(change["kind"], change["field"]) for change in changes] != [case[:2] for case in wanted]
            or [step["command"] for step in steps] != [case[2] for case in wanted]):
        yield f"{phase}: nobody tried the commands with every damaged pointer."
        return
    for (kind, field, command), step in zip(wanted, steps):
        name = f"{phase}: with the damage {kind!r}{f' of {field}' if field else ''}, {command}"
        if step["status"] != REFUSED or story.named(step) != {"pointer"}:
            yield f"{name} ended with status {step['status']} and named {story.named(step)}."
        if touched := story.touched(step, "artifacts", "approved", "served"):
            yield f"{name} changed {touched[0]}."
        if (step["pointer"] == story.before(step)["pointer"]) != (kind == "link"):  # A link leads to the old bytes.
            yield f"{name} did not meet a damaged pointer."


def crash_points(run):
    """Return the points of a crash map with the names of what the readers saw."""
    contents, points = contents_of(run["datasets"]), run["datasets"]["crash_map"]
    named = [judge([point[moment] for point in points], contents) for moment in MOMENTS]
    return [{**point, "views": views} for point, *views in zip(points, *named)]


# Checks. Each one yields a sentence for every problem that it finds. They judge what is there, and
# validate_evidence() makes sure that nothing is missing.

def incomplete_window_is_blocked(evidence):
    for story in stories(evidence, window_check="source_note"):
        late = [5, 6, 7] if story.request["missing_loads"] else [6] if story.request["changed_load"] else []
        if not late:
            continue
        steps = story.phase("window_2_early")
        if [(step["command"], step["status"]) for step in steps] != [("prepare", REFUSED)]:
            yield f"{story.name}: the incomplete window was not refused before its tables were packaged."
            continue
        yield from blocked(story, steps[0], {*late}, story.name)
        if (steps[0]["view"], steps[0]["release"]) != (WINDOW_1, 1):
            yield f"{story.name}: after the refusal the readers saw {steps[0]['view']}."
        if story.safe and WINDOW_2 not in [step["view"] for step in story.phase("window_2")]:
            yield f"{story.name}: the window was never released after its loads had arrived."
    for story in told(evidence, "loads"):
        for window, loads, view in ((1, range(1, 5), WINDOW_1), (2, range(5, 9), WINDOW_2)):
            for when, trials in (("", TRIALS), ("_late", LATE_TRIALS)):  # A window that has passed must stay closed.
                yield from refused_loads(story, f"window_{window}{when}_load", window, loads, trials)
            released = [(step["command"], step["status"]) for step in story.phase(f"window_{window}")]
            last = [step["view"] for step in story.phase(f"window_{window}")][-1:]
            if (released, last) != ([("prepare", 0), ("publish", 0)], [view]):
                yield f"Window {window} was not released after all of its loads had arrived."
    for story in stories(evidence, window_check="last_load", missing_loads=True):
        if INCOMPLETE not in [step["view"] for step in story.phase("window_2_early")]:
            yield f"{story.name}: the unsafe check did no harm, so the fault does not show."


def refused_loads(story, phase, window, loads, trials):
    """Require that a window with bad loads is refused, or with the unsafe check only one without its last load."""
    cases = [[(kind, load) for load, kind in zip(loads, trial) if kind != "whole"] for trial in trials]
    steps, failed = story.phase(phase), {}
    for entry in story.events("failed", phase=phase):
        failed.setdefault(entry["step"], []).append((entry["kind"], entry["load"]))
    # The source fails before a command, so its notes carry the number of the step before.
    if [failed.get(step["step"] - 1) for step in steps] != cases:
        yield f"{phase}: nobody tried missing and changed loads in all combinations."
    noted = story.request["window_check"] == "source_note"
    for case, step in zip(cases, steps):
        bad = {load for kind, load in case if noted or (kind, load) == ("missing", loads[-1])}
        name = f"{phase}: window {window} with {', '.join(f'load {load} {kind}' for kind, load in case)}"
        if (step["command"], step["status"]) != ("prepare", REFUSED if bad else 0):
            yield f"{name} was {'not ' if bad else ''}refused."
        if bad:
            yield from blocked(story, step, bad, name)


def blocked(story, step, loads, name):
    """Require that a refused window leaves nothing behind, and that the refusal names exactly its bad loads."""
    if touched := story.touched(step, "artifacts", "approved", "served"):
        yield f"{name}: the command changed {touched[0]} before it refused the window."
    if story.named(step) != loads:
        yield f"{name}: the refusal names {story.named(step)} and not exactly the loads {loads}."
    if any(step[name] != story.before(step)[name] for name in SHOWN):
        yield f"{name}: the refusal changed what the readers saw."


def changed_artifact_is_blocked(evidence):
    for story in stories(evidence, artifact_check="approved_digest", changed_artifact=True):
        if not story.events("changed", actor="somebody", phase="window_2"):
            yield f"{story.name}: nobody changed the artifact."
        first = story.phase("window_2", "publish")[:1]
        if not first or first[0]["status"] != REFUSED:
            yield f"{story.name}: the changed artifact was not refused."
            continue
        if story.named(first[0]) != {"fct_award.jsonl", "manifest.json"}:
            yield f"{story.name}: the refusal does not name the changed files, but {story.named(first[0])}."
        before = story.before(first[0])
        if any(first[0][name] != before[name] for name in SHOWN):
            yield f"{story.name}: the refused release changed what the readers saw."
        if story.touched(first[0], "served"):
            yield f"{story.name}: the command changed the served files before it refused the artifact."
        if CHANGED in [step["view"] for step in story.steps]:
            yield f"{story.name}: readers saw the changed artifact."
        if story.phase("window_2")[-1]["view"] != WINDOW_2:
            yield f"{story.name}: packaging again did not replace the changed artifact."
    for story in told(evidence, "damages"):
        yield from withstood(story, "damaged_next", "publish", 1, WINDOW_1, window=2)
        yield from withstood(story, "damaged_current", "publish", 2, WINDOW_2, window=2)
        yield from held(story, "pointer_next", "publish", "publish")
        if any(step["view"] != WINDOW_1 for step in story.phase("damaged_next")):
            yield "Readers saw a changed artifact that was not released yet."
    for story in told(evidence, "returns"):
        yield from withstood(story, "damaged_withdrawn", "publish", 3, WINDOW_1, window=2)
        if any(step["view"] != WINDOW_1 for step in story.phase("damaged_withdrawn")):
            yield "Readers saw a changed artifact that was not released again yet."
    for story in told(evidence, "retries"):
        for phase, release, view, window in (
                ("hidden_first", None, NOTHING, 1), ("hidden_next", 1, WINDOW_1, 2),
                ("hidden_current", 2, WINDOW_2, 2)):
            yield from withstood(story, phase, "publish", release, view, window, HIDDEN, tries=2)
            if phase != "hidden_current" and any(step["view"] != view for step in story.phase(phase)):
                yield f"{phase}: readers saw a changed artifact that was not released yet."
    for story in stories(evidence, artifact_check="own_manifest", changed_artifact=True):
        if CHANGED not in [step["view"] for step in story.phase("window_2")]:
            yield f"{story.name}: the unsafe check did no harm, so the fault does not show."


def previous_artifact_is_restored(evidence):
    for story in stories(evidence, window_check="source_note", restore="kept_artifact", changed_previous=False):
        first, restored = story.phase("window_1", "publish")[-1:], story.phase("restore")
        if not first or [step["status"] for step in restored] != [0]:
            yield f"{story.name}: the release was not restored."
            continue
        if restored[0]["files"] != first[0]["files"]:
            yield f"{story.name}: the restored bytes differ from those of the first release."
        if restored[0]["view"] != WINDOW_1:
            yield f"{story.name}: the restored release shows {restored[0]['view']}."
        number = story.before(restored[0])["release"] + 1
        if (restored[0]["digest"], restored[0]["release"]) != (first[0]["digest"], number):
            yield f"{story.name}: the pointer does not name the first artifact in a new release."
    for story in told(evidence, "returns"):
        bytes_of = {view: [step["files"] for step in story.phase(phase, "publish")]
                    for view, phase in ((WINDOW_1, "window_1"), (WINDOW_2, "window_2"))}
        # Whoever withdraws a restored release gets the release before it, which was withdrawn first.
        for phase, command, view, release in (
                ("restore", "restore", WINDOW_1, 3), ("after_restore", "publish", WINDOW_2, 4),
                ("withdraw_4", "restore", WINDOW_1, 5), ("withdraw_5", "restore", WINDOW_2, 6),
                ("withdraw_6", "restore", WINDOW_1, 7)):
            found = [(step["command"], step["status"], step["view"], step["release"]) for step in story.phase(phase)]
            if found != [(command, 0, view, release)]:
                yield f"{phase}: {found} is not release {release} with {view}."
            elif [step["files"] for step in story.phase(phase)] != bytes_of[view]:
                yield f"{phase}: the bytes differ from those of the first release of {view}."
        if not story.events("changed", actor="somebody", phase="withdraw_6"):
            yield "withdraw_6: nobody had damaged the current release, so nothing shows that it can be left."
    for story in told(evidence, "retries"):
        yield from left(story, "left_by_release", "publish", 3, WINDOW_1, window=2)
        yield from left(story, "left_by_restore", "restore", 4, WINDOW_2, window=1)
    for story in [*stories(evidence), *long_stories(evidence), *calm_stories(evidence)]:
        yield from misled(story)
    for story in stories(evidence, restore="repeat_build"):
        if [step["view"] for step in story.phase("restore")] != [WINDOW_2]:
            yield f"{story.name}: repeating the old build did no harm, so the fault does not show."


def misled(story):
    """Require that each new pointer names the release before it, and the one that it withdraws.

    Python must have announced each change of the pointer, and each artifact that it names. This also shows that it
    announces the changes of all commands in this run.
    """
    written = set()
    for step in story.steps:
        written.update(path.split("/")[1] for path in story.touched(step, "artifacts"))
        if step["phase"].startswith("pointer_"):
            continue
        name, before = f"{story.name}: after step {step['step']}", story.before(step)
        if not follows(step, before, step["command"], step["status"], story.request["restore"] == "kept_artifact"):
            yield f"{name} the pointer does not follow from the release before it."
        if (any(step[field] != before[field] for field in POINTER_FIELDS)
                and "served/current.json" not in story.touched(step, "served")):
            yield f"{name} the pointer is another one, but nobody announced its change."
        if step["digest"] and str(step["digest"])[:12] not in written:
            yield f"{name} readers use an artifact, but nobody announced that it was written."


def served_output_reconciles(evidence):
    whole = {NOTHING: None, WINDOW_1: 1, WINDOW_2: 2}
    for story in filter(lambda story: story.safe, stories(evidence)):
        for step in story.steps:
            if step["view"] not in whole:
                yield f"{story.name}: after step {step['step']} the readers saw {step['view']}."
            elif step["window"] != whole[step["view"]]:
                yield f"{story.name}: step {step['step']} shows {step['view']} as window {step['window']}."
        if [view for view, _ in itertools.groupby(step["view"] for step in story.steps)][:3] != [*whole]:
            yield f"{story.name}: the readers did not see both windows one after the other."
    for story in [*stories(evidence), *long_stories(evidence), *calm_stories(evidence)]:
        yield from mislabelled(story)
    for story in long_stories(evidence):
        for step in story.steps:
            # Somebody may let the artifact of a release lead to another one. The next command repairs it.
            if (not step["phase"].startswith("pointer_") and step["phase"] != "hidden_current"
                    and step["view"] in whole and step["window"] != whole[step["view"]]):
                yield f"{step['phase']}: step {step['step']} shows {step['view']} as window {step['window']}."
    for story in told(evidence, "loads"):
        for phase in [f"contradiction_{window}{when}" for window in (1, 2) for when in ("", "_late")]:
            if story.request["window_check"] == "source_note":
                yield from contradicted(story, phase)
    for story in told(evidence, "damages"):
        if [step["status"] for phase in ("no_awards", "unused") for step in story.phase(phase)] != [0, 0]:
            yield "The artifact of a window without awards was not approved, or not kept until its release."
        if [(step["status"], step["view"]) for step in story.phase("first_again")] != [(0, WINDOW_1)]:
            yield "The artifact of the first release was not kept until somebody released it again."


def contradicted(story, phase):
    """Require that tables which contradict each other are refused, also when somebody tries them again."""
    steps, tried = story.phase(phase), [kind for kind in CONTRADICTIONS for _ in range(2)]
    if ([entry["kind"] for entry in story.events("contradicted", actor="somebody", phase=phase)] != CONTRADICTIONS
            or len(steps) != len(tried)):
        yield f"{phase}: nobody tried to release tables that contradict each other."
    for kind, step in zip(tried, steps):
        if (step["status"] != REFUSED or story.touched(step, "approved", "served")
                or any(step[name] != story.before(step)[name] for name in SHOWN)):
            yield f"{phase}: tables with {kind} were approved."


def mislabelled(story):
    """Require that manifest, ledger and seal say what the reader found, whenever a command has done its work.

    A killed command may leave other tables. It still leaves a pointer to an artifact that is whole and approved.
    """
    files, texts = files_in(story.datasets), texts_of(story.datasets)
    for step in story.steps:
        if step["status"] > 0 or step["release"] is None or step["phase"].startswith("pointer_"):
            continue
        name = f"{story.name}: after step {step['step']}"
        if not step["status"] and not described(step, files, texts):
            yield f"{name} the manifest names another window, digest or number of rows than the reader found."
        tampered = story.request["changed_artifact"] and story.request["artifact_check"] == "own_manifest"
        if step["ledger"] != step["digest"] or step["manifest"] != step["digest"] and not tampered:
            yield f"{name} the name of the artifact is not the digest of its manifest and of its entry in the ledger."
        pointer = json.loads(texts[step["pointer"]])
        others = canonical({name: value for name, value in pointer.items() if name != "seal"})
        if step["seal"] != sha256(others.encode()).hexdigest():
            yield f"{name} the seal of the pointer is not the digest of its other fields."


def every_kill_leaves_one_whole_release(evidence):
    ends = {"window_1": ((NOTHING, None), (WINDOW_1, 1)), "window_2": ((WINDOW_1, 1), (WINDOW_2, 2)),
            "repair": ((None, 2), (WINDOW_2, 2)), "restore": ((WINDOW_2, 2), (WINDOW_1, 3)),
            "after_restore": ((WINDOW_1, 3), (WINDOW_2, 4)), "withdraw_4": ((WINDOW_2, 4), (WINDOW_1, 5)),
            "withdraw_5": ((WINDOW_1, 5), (WINDOW_2, 6))}
    for run in [*evidence["maps"], *evidence["errors"]]:
        switch, points, timeline = run["request"]["switch"], crash_points(run), witnessed(run["datasets"])
        files, texts = files_in(run["datasets"]), texts_of(run["datasets"])
        steps = [(step["phase"], step["command"]) for step in run["datasets"]["seen"] if step["status"] == 0]
        # Readers of copies notice neither the change of an artifact nor its repair.
        if steps != [(phase, command) for phase, commands in PHASES.items() for command in commands
                     if switch == "pointer" or phase != "repair"]:
            yield f"{switch}: the run without kills performed {steps}."
            continue
        views = judge(run["datasets"]["seen"], contents_of(run["datasets"]))
        lasting = {phase: look for (phase, _), look in zip(steps, run["datasets"]["seen"])}  # after its last command
        for number, (phase, command) in enumerate(steps, 1):
            shown = views[number - 1], run["datasets"]["seen"][number - 1]["release"]
            if shown != ends[phase][command != "prepare" or phase == "repair"]:
                yield f"{switch}, {phase}: without a kill, {command} left {shown[0]} as release {shown[1]}."
            here = [point for point in points if (point["phase"], point["command"]) == (phase, command)]
            name = f"{run['request']['mode']}, {switch}, {phase}, {command}"
            calm = [entry for entry in timeline if entry["step"] == number]
            yield from gaps(name, here, calm)
            yield from hurried(name, calm, lasting[phase], run["datasets"])
            switched = next((entry["number"] for entry in calm if "bytes" in entry and entry["event"] == "change"
                             and entry["paths"][-1] == "served/current.json"), None)  # Another change is no move.
            if (phase, command) == ("repair", "prepare"):
                whole = run["datasets"]["seen"][number - 2]["content"]  # what the release showed before the damage
                yield from torn(name, here, contents_of(run["datasets"]), whole)
            old, new = ends[phase]
            for point in here:
                kill = f"{name}: a kill {'in the middle of' if point['half'] else 'before'} change {point['number']}"
                killed, successor, repeated = [
                    (view, point[moment]["release"]) for view, moment in zip(point["views"], MOMENTS)]
                right = new if switched and point["number"] > switched else old
                if switch == "pointer" and phase != "repair" and killed != right:
                    yield f"{kill} left {killed[0]} as release {killed[1]}."
                if point["change"] == "end" and (command != "prepare" or phase == "repair") and killed != new:
                    yield f"{kill} came after the end of the command, but the readers saw {killed[0]}."
                look = point["killed"]  # In the phase "repair", somebody has changed the manifest, but not the ledger.
                if look["digest"] and (look["digest"] != look["ledger"]
                                       or phase != "repair" and look["digest"] != look["manifest"]):
                    yield f"{kill} left a release without its manifest or its entry in the ledger."
                if successor != new or point["successor"]["status"]:
                    yield f"{kill} ended with {successor[0]} as release {successor[1]} after the successor."
                look = point["successor"]
                if look["digest"] and (not described(look, files, texts)
                                       or not look["digest"] == look["manifest"] == look["ledger"]):
                    yield f"{kill} ended with a manifest or a ledger that does not fit the tables."
                if any(point["successor_ends"]) or len(point["successor_ends"]) != len(ends_of(phase, command)):
                    yield f"{kill}: the successor's commands ended with {point['successor_ends']}."
                if (point["repeated"] != point["successor"] or point["repeated_changes"] != 0
                        or point["repeated_ends"] != point["successor_ends"]):
                    yield f"{kill}: repeating the finished phase changed something or failed."
                if any(not path.startswith("staging/") for path in point["left"]):
                    yield f"{kill} left {point['left']}, and not only files in staging."
                if point["leftovers"] != []:
                    yield f"{kill} left other files than a run without a kill: {point['leftovers']}."
            if switch == "copy" and command != "prepare" and MIXTURE not in [point["views"][0] for point in here]:
                yield f"{name}: the unsafe switch never showed a mixture, so these kills prove nothing."
    # Nobody kills the commands of the other stories, but a kill could hit them as well.
    for story in [*stories(evidence, switch="pointer"), *long_stories(evidence)]:
        yield from disturbed(story)


def ends_of(phase, command):
    """Return the commands that finish a phase after a kill."""
    return PHASES[phase][PHASES[phase].index(command):]


def hurried(name, calm, look, datasets):
    """Require that whatever takes its place is complete. A dead process takes along what it still holds back.

    The kills cannot show this, because Python announces nothing between the move and the end of the write.
    """
    artifact, texts = f"artifacts/{str(look['digest'])[:12]}", texts_of(datasets)
    sizes = {place: len(texts[text]) for place, text in (
        ("served/current.json", look["pointer"]), (artifact.replace("artifacts", "approved") + ".json", look["ledger"]),
        (f"{artifact}/manifest.json", look["manifest"])) if text}
    tables = {f"{artifact}/{table}.jsonl": 0 for table in look["lines"]}
    for row in datasets["contents"]:
        if row["content"] == look["content"]:
            tables[f"{artifact}/{row['table']}.jsonl"] += len(row.get("text", canonical(row["row"]) + "\n"))
    sizes |= {**tables, artifact: sum(tables.values()) + sizes.get(f"{artifact}/manifest.json", 0)}
    for entry in calm:
        place = entry["paths"][-1] if entry["event"] == "change" and "bytes" in entry else None
        if place in sizes and entry["bytes"] != sizes[place]:
            yield f"{name}: {place} took its place with {entry['bytes']} of its {sizes[place]} bytes."


def disturbed(story):
    """Require that each file is written in staging, and that nothing goes that a reader may be using.

    Readers may use any artifact, also an old one. What somebody has put in the place of an artifact or of its files may
    go, directly before the right one returns. An artifact that is new in the same command may go, if its tests fail.
    """
    for step in story.steps:
        name, changes = f"{story.name}: {step['phase']}, step {step['step']}", story.events("change", step=step["step"])
        earlier = [entry for entry in story.events("changed", actor="somebody") if entry["step"] < step["step"]]
        other = {f"artifacts/{entry['artifact']}" for entry in earlier[-1:] if entry["file"] == "artifact"}
        new = set()
        for entry, following in zip(changes, [*changes[1:], None]):
            change, path = entry["change"], entry["paths"][0]
            if change == "open" and not path.startswith("staging/"):
                yield f"{name} writes {path} in its place, where a kill leaves a part of it."
            artifact, file = "/".join(path.split("/")[:2]), "/".join(path.split("/")[2:])
            if (change in ("remove", "rmdir", "rename") and artifact.startswith("artifacts/") and artifact not in new
                    and file in ("", *TABLE_FILES, "manifest.json")):
                returns = following is not None and following["paths"][-1] == path
                if not returns or not file and (artifact not in other or change == "rmdir"):
                    yield f"{name} takes {path} away from its readers."
            new.update(entry["paths"][1:])


def torn(name, points, contents, right):
    """While packaging repairs the served artifact, readers must find each table as it was or as it must be."""
    right, damaged = contents[right], contents.get(points[0]["killed"]["content"], {}) if points else {}
    if damaged.keys() != set(TABLES) or sum(damaged[table] != right[table] for table in TABLES) < 2:
        yield f"{name}: the served artifact was not damaged, so these kills prove nothing."
        return
    for point in points:
        tables = contents.get(point["killed"]["content"], {})
        if bad := [table for table in TABLES if tables.get(table) not in (damaged[table], right[table])]:
            yield f"{name}: a kill at change {point['number']} left readers without a whole {bad[0]}."
        if point["killed"]["release"] != 2:
            yield f"{name}: a kill at change {point['number']} left release {point['killed']['release']}."


def places(paths):
    """A program may choose a new name in staging each time. Every other name must be the same in each process."""
    return ["staging" if path.startswith("staging/") else path for path in paths]


def gaps(name, points, calm):
    """Compare a crash map with the changes that the same command announced when nobody killed it."""
    changes = [(entry["number"], entry["change"], entry["paths"]) for entry in calm if entry["event"] == "change"]
    sizes = {entry["number"]: entry["bytes"] for entry in calm if entry["event"] == "wrote"}
    wanted = [*changes, (len(changes) + 1, "end", [])]
    if [number for number, *_ in changes] != list(range(1, len(changes) + 1)):
        yield f"{name}: the announced changes have gaps."
    if [(point["number"], point["change"], point["paths"]) for point in points if point["half"] is None] != wanted:
        yield f"{name}: the kills do not cover every change."
    if [(point["number"], point["half"]) for point in points if point["half"] is not None] != [
            (number, sizes[number] // 2) for number in sorted(sizes) if sizes[number] > 1]:
        yield f"{name}: the kills do not cover every write."
    fails = name.startswith("error")  # In an error map, the change fails instead. That is neither a kill nor a refusal.
    for point in points:
        if point["status"] != (FAILED if fails else KILLED if point["half"] is None else CUT_OFF):
            yield f"{name}: at change {point['number']} the process ended with status {point['status']}."
        change, paths = point["killed_before"]
        if (change, places(paths)) != (point["change"], places(point["paths"])):
            yield f"{name}: a kill hit {point['killed_before']} instead of change {point['number']}."
        if point["bytes"] not in {point["half"] or 0, *([0] if fails else [])}:  # Whoever lives may clean up.
            yield f"{name}: the kill in change {point['number']} left {point['bytes']} bytes on the disk."
    # Whatever the program calls its files, it must write each table, and make the release visible. It may use one name
    # in staging again and again.
    written = [change for _, change, _ in changes].count("open")
    if "prepare" in name and written < (2 if "repair" in name else len(TABLES)):
        yield f"{name}: fewer writes were announced than there are tables to write."
    served = {path for _, _, paths in changes for path in paths if path.startswith("served/")}
    tables = TABLE_FILES if "copy" in name else []
    for path in [paths[0] for _, change, paths in changes if change == "open"]:
        if not path.startswith("staging/") and path not in [f"served/{file}" for file in tables]:
            yield f"{name}: the command writes {path} in its place, where a kill leaves a part of it."
    idle = "prepare" in name or "repair" in name  # Neither of them releases anything.
    wanted = set() if idle else {f"served/{file}" for file in ("current.json", *tables)}
    if served != wanted:
        yield f"{name}: the command changed {sorted(served)} and not {sorted(wanted)}."


def predicted(request):
    """Work out from the description of the stage what each command ends with and what the readers see after it."""
    done, story, last = 0, [], (NOTHING, None)

    def then(phase, command, status=done, view=None, release=None):
        nonlocal last
        last = (view or last[0], release or last[1])
        story.append((phase, command, status, *last))

    then("window_1", "prepare")
    then("window_1", "publish", view=WINDOW_1, release=1)
    then("window_1_again", "prepare")
    then("window_1_again", "publish")
    if request["missing_loads"] or request["changed_load"]:
        if request["window_check"] == "source_note":
            then("window_2_early", "prepare", REFUSED)
        else:
            then("window_2_early", "prepare")
            then("window_2_early", "publish", view=INCOMPLETE, release=2)
    before, number = last
    then("window_2", "prepare")
    noticed = request["changed_artifact"] and request["artifact_check"] == "approved_digest"
    if noticed:
        then("window_2", "publish", REFUSED)
        then("window_2", "prepare")
    if request["crash"]:
        then("window_2", "publish", KILLED, view=MIXTURE if request["switch"] == "copy" else None)
    served = CHANGED if request["changed_artifact"] and not noticed else WINDOW_2
    then("window_2", "publish", view=served, release=number + 1)
    then("window_2_again", "publish")
    if request["changed_previous"]:
        then("restore", "restore", REFUSED)
        then("restore_again", "restore", REFUSED)
        return story
    then("restore", "restore", view=before if request["restore"] == "kept_artifact" else WINDOW_2, release=number + 2)
    then("restore_again", "restore")
    return story


def every_choice_ends_as_predicted(evidence):
    for run in evidence["designs"]:
        if [step["case"] for step in run["datasets"]["seen"] if step["step"] == 1] != [*range(1, len(CASES) + 1)]:
            yield f"{run['request']}: the run did not combine the faults in all ways."
    for story in stories(evidence):
        found = [tuple(map(step.get, ("phase", "command", "status", "view", "release"))) for step in story.steps]
        for number, (step, right) in enumerate(itertools.zip_longest(found, predicted(story.request)), 1):
            if step != right:
                yield f"{story.name}: step {number} was {step} and not {right}."
                break


def repeated_release_changes_nothing(evidence):
    for story in stories(evidence, changed_previous=False):
        for phase in ("window_1_again", "window_2_again", "restore_again"):
            if not (steps := story.phase(phase)):
                yield f"{story.name}: {phase} is missing."
            for step in steps:
                before = story.before(step)
                if step["status"] or any(step[name] != before[name] for name in SHOWN):
                    yield f"{story.name}: {phase} did not leave the release as it was."
                if changes := story.events("change", step=step["step"]):
                    yield f"{story.name}: {phase} changed {len(changes)} files."
    for story in told(evidence, "damages"):
        yield from late(story, "late_release")
        for phase in ("wrong_first", "wrong_next", "wrong_current"):
            yield from misnamed(story, phase, *WRONG_NUMBERS[phase])
    for story in told(evidence, "returns"):
        for phase in ("late_withdrawn", "late_first", "late_restore", "withdraw_4_again", "withdraw_5_again",
                      "withdraw_6_again", "late_withdraw"):
            yield from late(story, phase)
        yield from misnamed(story, "wrong_restored", *WRONG_NUMBERS["wrong_restored"])
    for story in told(evidence, "retries"):
        yield from late(story, "window_2_prepared_again")


def late(story, phase):
    """Require that a command which comes once more, or too late, changes nothing.

    A repeat of a finished command succeeds. A late release is refused, because readers do not get what it asks for. If
    they already see its artifact, it may also succeed. So may a late restore, whose release was withdrawn long ago.
    """
    if len(steps := story.phase(phase)) != 1:
        yield f"{phase} is missing."
    for step in steps:
        before = story.before(step)
        if (step["status"] not in outcomes(phase, step["command"]) or story.events("change", step=step["step"])
                or any(step[name] != before[name] for name in SHOWN)):
            yield f"{phase}: a command that came again went from release {before['release']} to {step['release']}, " \
                  f"which shows {step['view']}, and ended with status {step['status']}."


def misnamed(story, phase, after, withdraw):
    """Require that a command which names a wrong release is refused and changes nothing."""
    steps, wanted = story.phase(phase), [*(("publish", number) for number in after),
                                         *(("restore", number) for number in withdraw)]
    named = [entry["release"] for entry in story.events("named", actor="scheduler", phase=phase)]
    if [*itertools.zip_longest((step["command"] for step in steps), named)] != wanted:
        yield f"{phase}: nobody named all wrong releases."
    for (command, number), step in zip(wanted, steps):
        before = story.before(step)
        if (step["status"] != REFUSED or story.events("change", step=step["step"])
                or any(step[name] != before[name] for name in SHOWN)):
            yield f"{phase}: {command} named release {number}, but it went from release {before['release']} to " \
                  f"{step['release']} with status {step['status']}."


def changed_previous_artifact_is_refused(evidence):
    for story in stories(evidence, changed_previous=True):
        if not story.events("changed", actor="somebody", phase="window_2_again"):
            yield "Nobody changed the previous artifact."
        for step in story.steps[-2:]:
            if ((step["command"], step["status"]) != ("restore", REFUSED)
                    or story.named(step) != {"fct_award.jsonl", "manifest.json"}):
                yield f"The changed artifact was not refused by name: status {step['status']}, {story.named(step)}"
            if (step["view"], step["release"]) != (WINDOW_2, 2):
                yield f"After the refusal the readers saw {step['view']} as release {step['release']}."
            if story.touched(step, "served"):
                yield "The restore changed the served files before it refused the artifact."
    for story in told(evidence, "damages"):
        yield from withstood(story, "damaged_previous", "restore", 2, WINDOW_2, window=1)
        yield from held(story, "pointer_current", "publish", "restore")
        if any(step["view"] != WINDOW_2 for step in story.phase("damaged_previous")):
            yield "Readers saw a changed previous artifact."
    for story in told(evidence, "returns"):
        yield from withstood(story, "damaged_restored", "restore", 3, WINDOW_1, window=1)
        yield from withstood(story, "damaged_withdraw_4", "restore", 4, WINDOW_2, window=1)
        yield from withstood(story, "damaged_withdraw_5", "restore", 5, WINDOW_1, window=2)
        yield from held(story, "pointer_restored", "publish", "restore")
    for story in told(evidence, "retries"):
        yield from withstood(story, "hidden_previous", "restore", 2, WINDOW_2, 1, HIDDEN, tries=2)
        if any(step["view"] != WINDOW_2 for step in story.phase("hidden_previous")):
            yield "hidden_previous: readers saw a changed previous artifact."


def artifacts_come_from_the_warehouse(evidence):
    for run in evidence["warehouse"]:
        builds = run["datasets"]["builds"]
        if warehouse.performed(builds) != WAREHOUSE_BUILDS or any(build["exit_status"] for build in builds):
            yield f"The warehouse performed other builds: {warehouse.performed(builds)}."
        if any(build["failed_tests"] or build["tests"] != warehouse.TESTS for build in builds):
            yield "A build did not pass all tests of the warehouse."
        if tables_file(run["datasets"]) != project_files()[TABLE_ROWS]:
            yield f"The warehouse built other rows than {TABLE_ROWS} holds."
        if names := [*unbuilt(run["datasets"])]:
            yield f"The rows of the builds do not follow from each other: {', '.join(names)}."
    pages = read_lines(project_files()[PAGES])
    notes = [{"window": window, "loads": [{"load": page["load"], "sha256": sha256(page["body"].encode()).hexdigest()}
                                          for page in pages if page["load"] in loads]}
             for window, loads in ((1, range(1, 5)), (2, range(5, 9)))]
    if project_files()[PAGES] != warehouse.project_files()[PAGES] or read_lines(project_files()[NOTES]) != notes:
        yield "The pages or the notes of the source do not fit the warehouse stage."


CHECKS = {
    incomplete_window_is_blocked: "A window with missing or changed loads is refused by name, and nothing is released",
    changed_artifact_is_blocked: "An artifact that changed after its approval is refused, also with a fitting manifest",
    previous_artifact_is_restored: "Going back serves the bytes of the first release again, and they reconcile",
    served_output_reconciles: "Everything that readers saw fits the raw pages of one whole window",
    every_kill_leaves_one_whole_release: "A kill before any change or in any write leaves one whole release",
    every_choice_ends_as_predicted: "All 16 designs end as predicted for all 8 combinations of faults",
    repeated_release_changes_nothing: "Repeating a finished release or restore changes no file",
    changed_previous_artifact_is_refused: "A changed previous artifact is not restored, and the current release stays",
    artifacts_come_from_the_warehouse: "The warehouse stage builds exactly the tables that this stage releases",
}


def assess(evidence):
    """Return the problems that each check finds."""
    return {check.__name__: list(check(evidence)) for check in CHECKS}


def output_files(datasets):
    """Work out the files in which a run has published its rows."""
    bodies = {name: "".join(canonical(row) + "\n" for row in rows).encode() for name, rows in datasets.items()}
    return {f"{name}/part-00000.jsonl": {"rows": len(datasets[name]), "sha256": digest(body)}
            for name, body in bodies.items()}


def validate_run(name, entry):
    """Reject a run that does not belong to its request and the current files, or whose rows do not fit together.

    Return its ID, the name of its project, the revision, and what its container reported about itself.
    """
    if entry.keys() != {"request", "attempt", "datasets"} or entry["attempt"].keys() != {"manifest", *TOLD}:
        raise ValueError(f"A recorded run has other fields than a run has: {entry.get('request')}")
    manifest, dbt, request = validate(entry["attempt"]["manifest"]), name == "warehouse", entry["request"]
    data, code = source_digests(warehouse_files() if dbt else project_files())
    if ((manifest["code"]["runner_digest"], manifest["code"]["digest"], manifest["input"]["files"])
            != (runs.RUNNER_DIGEST, code, data)
            or dbt and warehouse.installed_packages(manifest) != warehouse.locked_packages()
            or not is_pinned(manifest["dependencies"]["image"], dbt)):
        raise ValueError(f"Release evidence describes older code, input or runtime. Record it again: {RECORD}")
    if differ(entry["attempt"]["cleanup"], TIDY):
        raise ValueError("A recorded release run was not cleaned up")
    settings = (warehouse.settings_of if dbt else settings_of)(request)
    seed = settings.pop("seed")
    if (differ([manifest["manifest_version"], manifest["seed"], manifest["parameters"]],
               [MANIFEST_VERSION, seed, settings]) or entry["attempt"]["reason"] is not None
            or manifest["status"] != "succeeded" or differ(manifest["limits"], limits_of(name, request))):
        raise ValueError(f"A manifest does not belong to its request: {request}")
    if differ([rows_digest(entry["datasets"]), output_files(entry["datasets"])],
              [manifest["output"]["digest"], manifest["output"]["files"]]):
        raise ValueError(f"Recorded rows were changed: {request}")
    try:
        problem = None if dbt else next(unfounded(settings, entry["datasets"]), None)
    except (LookupError, TypeError, AttributeError) as error:
        problem = f"{type(error).__name__}: {error}"
    if problem:
        raise ValueError(f"Recorded rows do not follow from each other: {request}. {problem}")
    return (manifest["run_id"], manifest["project_id"], canonical([manifest["code"][name] for name in (
        "revision", "dirty")]), canonical(manifest["dependencies"]))


def is_pinned(image, dbt):
    """The dbt image is built from a recipe and a lock file, so only its name is known. Its ID differs each time."""
    return re.fullmatch(re.escape(container.DBT) + "@sha256:[0-9a-f]{64}", image) if dbt else image == container.IMAGE


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    asked = {name: [entry["request"] for entry in evidence.get(name, [])] for name in PLAN}
    if evidence["kind"] != "recorded_local_execution" or differ(asked, PLAN):
        raise ValueError("Incomplete release evidence")
    if (evidence.keys() != {"kind", "generated_utc", "host", "rows", "digest", *PLAN}
            or evidence["host"].keys() != {"code"} or not TIMESTAMP.fullmatch(evidence["generated_utc"])):
        raise ValueError("The release evidence has other fields than a recording has")
    if evidence != sealed(evidence):
        raise ValueError("Somebody edited the recorded release evidence")
    if evidence["host"]["code"] != HOST_DIGEST:
        raise ValueError(f"Older checks judged the release evidence. Record it again: {RECORD}")
    recorded, evidence = evidence, unpack(evidence)
    if differ(sealed(pack(evidence)), recorded):
        raise ValueError("The release evidence holds rows that no run refers to, or refers to them in another way")
    run_ids, projects, revisions, containers = zip(*(
        validate_run(name, entry) for name in PLAN for entry in evidence[name]))
    if len({*run_ids}) != len(run_ids) or {*projects} != {f"release-{number}" for number in range(len(projects))}:
        raise ValueError("One recorded run stands for several requests")
    if len({*revisions}) != 1 or len({*containers}) != 2:  # that of the warehouse, and one for all other runs
        raise ValueError("The recorded runs do not come from one recording")
    for name, problems in assess(evidence).items():
        if problems:
            raise ValueError(f"Release evidence fails {name}: {problems[0]}")
    return recorded


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started = time.monotonic()
    runs.identity()
    try:
        with tempfile.TemporaryDirectory(prefix="studio-release-") as root:
            evidence = record(root)
        unpacked = unpack(evidence)
        problems = assess(unpacked)
        if not any(problems.values()):
            validate_evidence(evidence)
    except (RuntimeError, ValueError) as error:
        sys.exit(f"The check could not finish. {error}")
    except (LookupError, TypeError) as error:
        sys.exit(f"The check could not finish, because a run published something else. {type(error).__name__}: {error}")
    for name, found in problems.items():
        print(f"{'FAIL' if found else 'PASS'}  {name}", flush=True)
        for problem in found[:3]:
            print(f"      {problem}", file=sys.stderr, flush=True)
    if any(problems.values()):
        sys.exit(1)
    points = [point for run in unpacked["maps"] for point in run["datasets"]["crash_map"]]
    deaths = Counter(point["half"] is None for point in points)
    print(f"Verified {sum(map(len, PLAN.values()))} recorded runs in {time.monotonic() - started:.1f} s. "
          f"{deaths[True]} kills came before a change or at the end, and {deaths[False]} in the middle of a write.")
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(evidence, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
