"""Reproduce the S4 acceptance check with real containers and write its evidence.

Run from the repository root:
    python -m release.acceptance --output release-evidence.json

The checks read recorded runs, so the site build and the tests repeat them on the published evidence. They ignore what
the release program says about itself, except for the reason of a refusal, which must name what is wrong. The witnesses
are a reader in a process of its own, Python's announcements of every change of the file system, the supervisor that
sees how a process ended, and the host, which works out the right tables from the raw pages.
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
from release.reconcile import CHANGED, INCOMPLETE, MIXTURE, NOTHING, WINDOW_1, WINDOW_2, contents_of, judge
from warehouse import acceptance as warehouse
from warehouse.lab import LIMITS, PAGES, TABLES, read_lines, states
from workspace_runner import container, runs
from workspace_runner.acceptance import TIDY, brief, require
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import canonical, digest, files_digest, rows_digest, utc_now, validate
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
    "stories": [dict.fromkeys(FAULTS, True), {"changed_load": True}, {"changed_previous": True}],
    "warehouse": [{}],
}
PARALLEL = 4
MAP_LIMITS = {**DEFAULT_LIMITS, "cpu_percent": 200, "timeout_seconds": 120}
# SIGKILL from the supervisor, SIGXFSZ from the system in the middle of a write, and the refusal of the program
KILLED, CUT_OFF, REFUSED = -9, -25, 3
BUILDS, TABLE_ROWS, NOTES = "input/builds.jsonl", "input/tables.jsonl", "input/windows.jsonl"
# The builds behind input/tables.jsonl. The last one repeats window 1 in a warehouse that already holds everything.
WAREHOUSE_BUILDS = [("backfill", first, last, False) for first, last in ((1, 4), (8, 8), (4, 7), (1, 4))]
MOMENTS = ("killed", "successor", "repeated")
PHASES = {"window_1": ("prepare", "publish"), "window_2": ("prepare", "publish"), "repair": ("prepare", "publish"),
          "restore": ("restore",)}
# Every change that somebody tries on an artifact, and what the refusal must name.
DAMAGES = [*((name, name) for name in ("dim_player", "dim_date", "fct_award", "quarantine", "team_points")),
           ("manifest", "manifest"), ("lost", "dim_date"), ("folder", "notes"), ("ledger", "ledger"),
           ("fitting", "fct_award")]
CONTRADICTIONS = ["an award twice", "no player", "no total"]
# What no manifest of this stage names: its checks, and the checks and tables of the older stages that they ask.
HOST_DIGEST = files_digest({"older stages": warehouse.HOST_DIGEST, **{
    path.name: digest(path.read_bytes()) for path in Path(__file__).parent.glob("[!.]*.py")}})
project_files = functools.cache(lab.project_files)  # The checks ask for it often. Nobody may change it.


# Recording

def settings_of(request):
    return {**json.loads(project_files()["parameters.json"]), **SETTINGS, **request}


def record_run(create, request, runner, files):
    project = create(files, MAP_LIMITS if "mode" in request else DEFAULT_LIMITS)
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

    def __init__(self, request, seen, views, timeline):
        self.request, self.timeline = {**SETTINGS, **request}, timeline
        self.steps = [{**step, "view": view} for step, view in zip(seen, views)]
        unsafe = [self.request[name] for name in DESIGNS if self.request[name] != SAFE[name]]
        faults = [name for name, value in self.request.items() if value is True]
        self.name = f"{', '.join(unsafe) or 'safe'} ({', '.join(faults) or 'no fault'})"

    def phase(self, name, command=None):
        return [step for step in self.steps if step["phase"] == name and command in (None, step["command"])]

    def events(self, event, **facts):
        return [entry for entry in self.timeline if entry["event"] == event and facts.items() <= entry.items()]

    def reason(self, step):
        return " ".join(entry["reason"] for entry in self.events("refused", step=step["step"]))

    def before(self, step):
        """Return what the readers saw before a command."""
        earlier = [other for other in self.steps if other["step"] < step["step"]]
        return earlier[-1] if earlier else {"view": NOTHING, "release": None, "content": None}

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
                entry for entry in timeline if entry.get("case") == case]))
    return [story for story in found if wanted.items() <= story.request.items()]


def damaged(evidence):
    """Return the stories in which somebody damages artifacts and old commands come late."""
    for run in evidence["damages"]:
        seen = run["datasets"]["seen"]
        views = judge(seen, contents_of(run["datasets"]))
        yield Story(run["request"], seen, views, witnessed(run["datasets"]))


def withstood(story, phase, command, release, view):
    """Require that every change of an artifact is refused by name, and that packaging again repairs it."""
    changes, steps = story.events("changed", actor="somebody", phase=phase), story.phase(phase)
    if [change["kind"] for change in changes] != [kind for kind, _ in DAMAGES]:
        yield f"{phase}: nobody changed the artifact in all ways."
        return
    found = [(step["command"], step["status"], step["release"]) for step in steps]
    wanted = [(command, REFUSED, release), ("prepare", 0, release)] * len(DAMAGES)
    for number, (step, right) in enumerate(itertools.zip_longest(found, wanted)):
        if step != right:
            yield f"{phase}: with the change {DAMAGES[min(number, len(wanted) - 1) // 2][0]!r}, {step} is not {right}."
            return
    for (kind, name), refused, repaired in zip(DAMAGES, steps[::2], steps[1::2]):
        if name not in story.reason(refused):
            yield f"{phase}: the refusal does not name the change {kind!r}: {story.reason(refused)!r}"
        if story.touched(refused, "served"):
            yield f"{phase}: the command changed the served files before it refused the change {kind!r}."
        if repaired["view"] != view:
            yield f"{phase}: after the repair of {kind!r} the readers saw {repaired['view']}."


def crash_points(run):
    """Return the points of a crash map with the names of what the readers saw."""
    contents, points = contents_of(run["datasets"]), run["datasets"]["crash_map"]
    named = [judge([point[moment] for point in points], contents) for moment in MOMENTS]
    return [{**point, "views": views} for point, *views in zip(points, *named)]


# Checks. Each one yields a sentence for every problem that it finds. They judge what is there, and
# validate_evidence() makes sure that nothing is missing.

def named_loads(reason):
    """Read which loads a refusal names. The number of a window, a count and the range of the window name none."""
    def spread(found):
        first, last = map(int, found.groups())
        return " " if (first, last) == (5, 8) or last > 8 else " ".join(map(str, range(first, last + 1)))

    for pattern, new in ((r"\bwindow \d+", " "), (r"\b\d+ (?:out )?of (?:the |its |all )?\d+\b", " "),
                         (r"(?<![\d,] )(?<!and )\b\d+ (?:missing |changed |late )?(?:loads?|pages?)\b", " "),
                         (r"\b(\d+) ?(?:to|-|until|through) ?(\d+)\b", spread)):
        reason = re.sub(pattern, new, reason, flags=re.IGNORECASE)
    return {int(number) for number in re.findall(r"\b\d+\b", reason)} & {*range(1, 9)} - {2}


def incomplete_window_is_blocked(evidence):
    for story in stories(evidence, window_check="source_note"):
        late = [5, 6, 7] if story.request["missing_loads"] else [6] if story.request["changed_load"] else []
        if not late:
            continue
        steps = story.phase("window_2_early")
        if [(step["command"], step["status"]) for step in steps] != [("prepare", REFUSED)]:
            yield f"{story.name}: the incomplete window was not refused before its tables were packaged."
            continue
        if touched := story.touched(steps[0], "artifacts", "approved", "served"):
            yield f"{story.name}: the command changed {touched[0]} before it refused the window."
        if named_loads(story.reason(steps[0])) != {*late}:
            yield f"{story.name}: the refusal does not name exactly the loads {late}: {story.reason(steps[0])!r}"
        if (steps[0]["view"], steps[0]["release"]) != (WINDOW_1, 1):
            yield f"{story.name}: after the refusal the readers saw {steps[0]['view']}."
        if story.safe and WINDOW_2 not in [step["view"] for step in story.phase("window_2")]:
            yield f"{story.name}: the window was never released after its loads had arrived."
    for story in stories(evidence, window_check="last_load", missing_loads=True):
        if INCOMPLETE not in [step["view"] for step in story.phase("window_2_early")]:
            yield f"{story.name}: the unsafe check did no harm, so the fault does not show."


def changed_artifact_is_blocked(evidence):
    for story in stories(evidence, artifact_check="approved_digest", changed_artifact=True):
        if not story.events("changed", actor="somebody", phase="window_2"):
            yield f"{story.name}: nobody changed the artifact."
        first = story.phase("window_2", "publish")[:1]
        if not first or first[0]["status"] != REFUSED:
            yield f"{story.name}: the changed artifact was not refused."
            continue
        if "fct_award" not in story.reason(first[0]):
            yield f"{story.name}: the refusal does not name the changed file: {story.reason(first[0])!r}"
        before = story.before(first[0])
        if any(first[0][name] != before[name] for name in ("content", "release")):
            yield f"{story.name}: the refused release changed what the readers saw."
        if story.touched(first[0], "served"):
            yield f"{story.name}: the command changed the served files before it refused the artifact."
        if CHANGED in [step["view"] for step in story.steps]:
            yield f"{story.name}: readers saw the changed artifact."
        if story.phase("window_2")[-1]["view"] != WINDOW_2:
            yield f"{story.name}: packaging again did not replace the changed artifact."
    for story in damaged(evidence):
        yield from withstood(story, "damaged_next", "publish", 1, WINDOW_1)
        yield from withstood(story, "damaged_current", "publish", 2, WINDOW_2)
        if any(step["view"] != WINDOW_1 for step in story.phase("damaged_next")):
            yield "Readers saw a changed artifact that was not released yet."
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
    for story in damaged(evidence):
        for phase, command, view, release in (("restore", "restore", WINDOW_1, 3),
                                              ("after_restore", "publish", WINDOW_2, 4)):
            found = [(step["command"], step["status"], step["view"], step["release"]) for step in story.phase(phase)]
            if found != [(command, 0, view, release)]:
                yield f"{phase}: {found} is not release {release} with {view}."
    for story in stories(evidence, restore="repeat_build"):
        if [step["view"] for step in story.phase("restore")] != [WINDOW_2]:
            yield f"{story.name}: repeating the old build did no harm, so the fault does not show."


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
    for story in damaged(evidence):
        steps = story.phase("contradiction")
        if ([entry["kind"] for entry in story.events("contradicted", actor="somebody")] != CONTRADICTIONS
                or len(steps) != len(CONTRADICTIONS)):
            yield "Nobody tried to release tables that contradict each other."
        for kind, step in zip(CONTRADICTIONS, steps):
            if step["status"] != REFUSED or story.touched(step, "approved", "served"):
                yield f"Tables with {kind} were approved."


def every_kill_leaves_one_whole_release(evidence):
    ends = {"window_1": ((NOTHING, None), (WINDOW_1, 1)), "window_2": ((WINDOW_1, 1), (WINDOW_2, 2)),
            "repair": ((None, 2), (WINDOW_2, 2)), "restore": ((WINDOW_2, 2), (WINDOW_1, 3))}
    for run in evidence["maps"]:
        switch, points, timeline = run["request"]["switch"], crash_points(run), witnessed(run["datasets"])
        steps = [(step["phase"], step["command"]) for step in run["datasets"]["seen"] if step["status"] == 0]
        # Readers of copies notice neither the change of an artifact nor its repair.
        if steps != [(phase, command) for phase, commands in PHASES.items() for command in commands
                     if switch == "pointer" or phase != "repair"]:
            yield f"{switch}: the run without kills performed {steps}."
            continue
        for number, (phase, command) in enumerate(steps, 1):
            here = [point for point in points if (point["phase"], point["command"]) == (phase, command)]
            name = f"{switch}, {phase}, {command}"
            yield from gaps(name, here, [entry for entry in timeline if entry["step"] == number])
            if (phase, command) == ("repair", "prepare"):
                whole = run["datasets"]["seen"][number - 2]["content"]  # what the release showed before the damage
                yield from torn(name, here, contents_of(run["datasets"]), whole)
            old, new = ends[phase]
            for point in here:
                kill = f"{name}: a kill {'in the middle of' if point['half'] else 'before'} change {point['number']}"
                killed, successor, repeated = [
                    (view, point[moment]["release"]) for view, moment in zip(point["views"], MOMENTS)]
                if switch == "pointer" and phase != "repair" and killed not in (old, new):
                    yield f"{kill} left {killed[0]} as release {killed[1]}."
                if point["change"] == "end" and command != "prepare" and killed != new:
                    yield f"{kill} came after the end of the command, but the readers saw {killed[0]}."
                if successor != new or point["successor"]["status"]:
                    yield f"{kill} ended with {successor[0]} as release {successor[1]} after the successor."
                if repeated != successor or point["repeated_changes"]:
                    yield f"{kill}: repeating the finished phase changed something."
                if point["leftovers"]:
                    yield f"{kill} left other files than a run without a kill: {', '.join(point['leftovers'])}."
            if switch == "copy" and command != "prepare" and MIXTURE not in [point["views"][0] for point in here]:
                yield f"{name}: the unsafe switch never showed a mixture, so these kills prove nothing."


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
    for point in points:
        if point["status"] != (KILLED if point["half"] is None else CUT_OFF):
            yield f"{name}: at change {point['number']} the process ended with status {point['status']}."
        change, paths = point["killed_before"]
        if (change, places(paths)) != (point["change"], places(point["paths"])):
            yield f"{name}: a kill hit {point['killed_before']} instead of change {point['number']}."
        if point["half"] is not None and point["bytes"] != point["half"]:
            yield f"{name}: the kill in change {point['number']} left {point['bytes']} bytes on the disk."
    # Whatever the program calls its files, it must create one for each table, and make the release visible.
    written = {path for _, change, paths in changes if change == "open" for path in paths}
    if "prepare" in name and len(written) < (2 if "repair" in name else len(TABLES)):
        yield f"{name}: fewer files were announced than there are tables to write."
    served = any(path.startswith("served") for _, _, paths in changes for path in paths)
    if "prepare" not in name and "repair" not in name and not served:
        yield f"{name}: no change of the served files was announced."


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
    if request["missing_loads"]:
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
    then("restore", "restore", view=before if request["restore"] == "kept_artifact" else WINDOW_2, release=number + 2)
    then("restore_again", "restore")
    return story


def every_choice_ends_as_predicted(evidence):
    for run in evidence["designs"]:
        if [step["case"] for step in run["datasets"]["seen"] if step["step"] == 1] != [*range(1, len(CASES) + 1)]:
            yield f"{run['request']}: the run did not combine the faults in all ways."
    for story in stories(evidence, changed_load=False, changed_previous=False):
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
                if step["status"] or any(step[name] != before[name] for name in ("content", "release", "previous")):
                    yield f"{story.name}: {phase} did not leave the release as it was."
                if changes := story.events("change", step=step["step"]):
                    yield f"{story.name}: {phase} changed {len(changes)} files."


    for story in damaged(evidence):
        for phase in ("late_release", "late_withdrawn", "late_restore"):
            if len(steps := story.phase(phase)) != 1:
                yield f"{phase} is missing."
            for step in steps:
                before = story.before(step)
                if (step["status"] not in (0, REFUSED) or story.events("change", step=step["step"])
                        or any(step[name] != before[name] for name in ("content", "release", "previous"))):
                    yield f"{phase}: an old command that came late went from release {before['release']} to " \
                          f"{step['release']}, which shows {step['view']}."


def changed_previous_artifact_is_refused(evidence):
    for story in stories(evidence, changed_previous=True):
        if not story.events("changed", actor="somebody", phase="window_2_again"):
            yield "Nobody changed the previous artifact."
        for step in story.steps[-2:]:
            if (step["command"], step["status"]) != ("restore", REFUSED) or "fct_award" not in story.reason(step):
                yield f"The changed artifact was not refused by name: status {step['status']}, {story.reason(step)!r}"
            if (step["view"], step["release"]) != (WINDOW_2, 2):
                yield f"After the refusal the readers saw {step['view']} as release {step['release']}."
            if story.touched(step, "served"):
                yield "The restore changed the served files before it refused the artifact."
    for story in damaged(evidence):
        yield from withstood(story, "damaged_previous", "restore", 2, WINDOW_2)
        yield from withstood(story, "damaged_restored", "restore", 3, WINDOW_1)
        if any(step["view"] != WINDOW_2 for step in story.phase("damaged_previous")):
            yield "Readers saw a changed previous artifact."


def artifacts_come_from_the_warehouse(evidence):
    for run in evidence["warehouse"]:
        builds = run["datasets"]["builds"]
        if warehouse.performed(builds) != WAREHOUSE_BUILDS or any(build["exit_status"] for build in builds):
            yield f"The warehouse performed other builds: {warehouse.performed(builds)}."
        if any(build["failed_tests"] or build["tests"] != warehouse.TESTS for build in builds):
            yield "A build did not pass all tests of the warehouse."
        if tables_file(run["datasets"]) != project_files()[TABLE_ROWS]:
            yield f"The warehouse built other rows than {TABLE_ROWS} holds."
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


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    asked = {name: [entry["request"] for entry in evidence[name]] for name in PLAN}
    if evidence["kind"] != "recorded_local_execution" or asked != json.loads(json.dumps(PLAN)):
        raise ValueError("Incomplete release evidence")
    if evidence != sealed(evidence):
        raise ValueError("Somebody edited the recorded release evidence")
    if evidence["host"]["code"] != HOST_DIGEST:
        raise ValueError(f"Older checks judged the release evidence. Record it again: {RECORD}")
    recorded, evidence = evidence, unpack(evidence)
    own, other, run_ids = source_digests(project_files()), source_digests(warehouse_files()), set()
    for name in PLAN:
        for entry in evidence[name]:
            manifest, dbt = validate(entry["attempt"]["manifest"]), name == "warehouse"
            data, code = other if dbt else own
            if ((manifest["code"]["runner_digest"], manifest["code"]["digest"], manifest["input"]["files"])
                    != (runs.RUNNER_DIGEST, code, data)
                    or dbt and warehouse.installed_packages(manifest) != warehouse.locked_packages()
                    or not dbt and manifest["dependencies"]["image"] != container.IMAGE):
                raise ValueError(f"Release evidence describes older code, input or runtime. Record it again: {RECORD}")
            if entry["attempt"]["cleanup"] != TIDY:
                raise ValueError("A recorded release run was not cleaned up")
            settings = (warehouse.settings_of if dbt else settings_of)(entry["request"])
            if {"seed": manifest["seed"], **manifest["parameters"]} != settings or manifest["status"] != "succeeded":
                raise ValueError(f"A manifest does not belong to its request: {entry['request']}")
            if rows_digest(entry["datasets"]) != manifest["output"]["digest"]:
                raise ValueError(f"Recorded rows were changed: {entry['request']}")
            run_ids.add(manifest["run_id"])
    if len(run_ids) != sum(map(len, PLAN.values())):
        raise ValueError("One recorded run stands for several requests")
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
