"""Reproduce the S7 acceptance check with real containers and write its evidence.

Run from the repository root:
    python -m metrics.acceptance --output metrics-evidence.json

The checks read recorded runs, so the site build and the tests repeat them on the published evidence. They never believe
a report. The witnesses are a calculation in plain Python from the raw rows, the ingestion stage with its own SQL, the
bytes of each exported file, and a prediction on paper for every design.
"""

import argparse
import functools
import itertools
import json
import queue
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from pathlib import Path

from ingestion.acceptance import feed_file
from metrics import lab
from metrics.lab import BUILDS, CHOICES, MOVES, PAGES, REFUNDS, SURPRISES, raw_rows, read_lines, steps
from metrics.larger_feed import larger_history, larger_input
from metrics.reconcile import AHEAD, NUMBERS, differences, expected, failing_tests, read_export, with_raw_rows
from warehouse.acceptance import HOST_DIGEST as WAREHOUSE_DIGEST
from warehouse.acceptance import LOCK, installed_packages, locked_packages
from warehouse.lab import LIMITS
from warehouse.reconcile import lines, replayed
from workspace_runner import container, runs
from workspace_runner.acceptance import TIDY, brief, require
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import canonical, digest, files_digest, rows_digest, utc_now, validate
from workspace_runner.store import Workspace, source_digests

RECORD = "python -m metrics.acceptance --output docs/evidence/metrics.json"
SAFE = {"day": "utc", "refunds": "award_day"}
# The predictions below rest on these settings. A new default in parameters.json must not change them.
SETTINGS = {"seed": 42, "mode": "story", "clock": "istanbul", **dict.fromkeys(SURPRISES, True), **SAFE, "export": "replace",
            "start_twice": False, "stop_on_failed_test": False}
PLAN = {
    "designs": [{"mode": "every_refund", "day": day, "refunds": refunds}
                for day in CHOICES["day"] for refunds in CHOICES["refunds"]],
    "histories": [*({"mode": "every_clock", "seed": seed} for seed in range(1, 4)),
                  {"mode": "every_clock", "seed": 1, "day": "session"}],
    "repeats": [{"mode": "every_refund", "seed": 7, "start_twice": True}],
    "blocked": [{"export": "append", "stop_on_failed_test": True}, {"refunds": "arrival_day", "stop_on_failed_test": True}],
}
PARALLEL = 3
STORY = [(1, 8), (9, 9), (10, 10), (11, 11)]  # the first and the last load of each build
CASES = [dict(zip(SURPRISES, values)) for values in itertools.product((True, False), repeat=len(SURPRISES))]
JOBS = list(itertools.product(CHOICES["clock"], CHOICES["export"]))
PUBLISHED = ("cohort_day", "cohort_total", "refund", "differences")  # what a run of one story publishes beside its builds
TESTS = 26  # of the dbt project, with those of the warehouse stage. No recorded design can show that a removed one is missing.
# From paper, not from any program: the points that are left when all refunds have arrived, by cohort and day.
LEFT = {"2026-01-04": {0: 0, 2: 6, 4: 2}, "2026-01-05": {0: 22, 1: 3, 2: 5}, "2026-01-07": {0: 7}}
# The awards of the story on paper: load, player, day in January and points. Award C contradicts itself, so it is not here.
AWARDS = {"A": (1, 7, 5, 8), "B": (2, 7, 5, 8), "D": (5, 5, 4, 4), "E": (8, 2, 5, 6), "F": (9, 5, 6, 7),
          "G": (9, 7, 6, 3), "H": (10, 2, 7, 10), "J": (10, 3, 7, 7), "I": (11, 5, 8, 2)}
# What no manifest of this stage names: its checks, and the older stages that they ask.
HOST_DIGEST = files_digest({"older stages": WAREHOUSE_DIGEST, **{
    path.name: digest(path.read_bytes()) for path in Path(__file__).parent.glob("[!.]*.py")}})
project_files = functools.cache(lab.project_files)  # The checks ask for it often. Nobody may change it.


# Recording

def settings_of(request):
    return {**json.loads(project_files()["parameters.json"]), **SETTINGS, **request}


def input_of(name, request):
    """Return the input files that a run reads instead of those of the project."""
    if name != "histories":
        return {}
    pages, moves, refunds = larger_input(request["seed"])
    return {file: feed_file(rows) for file, rows in {
        PAGES: pages, MOVES: moves, REFUNDS: refunds, BUILDS: history_of(request, len(pages))}.items()}


def history_of(request, loads):
    """Return the builds of a larger feed. One build is enough to show what the unsafe definition makes of every clock."""
    return larger_history(request["seed"], loads) if is_safe(request) else [{"first_load": 1, "last_load": loads}]


def perform(project, request, runner):
    project.write("parameters.json", parameters_file(**settings_of(request)))
    return runs.execute(project, runner=runner)


def record_run(create, name, request, runner, files):
    project = create({**files, **input_of(name, request)})
    attempt = require(perform(project, request, runner))
    if installed_packages(attempt["manifest"]) != locked_packages():
        raise RuntimeError(f"The image holds other packages than {LOCK.name}. "
                           f"Build it again with: {container.RUNTIMES['dbt'].build}")
    return {"request": request, "attempt": brief(attempt), "datasets": project.snapshot()[2]}


def record_blocked(create, name, request, runner, files):
    """Publish the right reports. Then let a problem stop the next run."""
    project = create(files)
    before = require(perform(project, {}, runner))
    attempt = perform(project, request, runner)
    errors, found = [line for line in attempt["log"].splitlines() if line.startswith("RuntimeError: ")], project.snapshot()[2]
    return {"request": request, "attempt": brief(attempt), "errors": errors, "before": before["manifest"]["run_id"],
            "after": project.current(), "left": {name: found.get(name, []) for name in PUBLISHED}}


def record(root, runner=None, plan=PLAN, files=None):
    """Perform a plan. Requests that run at the same time never share a workspace."""
    lanes, numbers, files = queue.SimpleQueue(), itertools.count(), files or project_files()
    for lane in range(PARALLEL):
        lanes.put(Path(root) / f"lane-{lane}")

    def task(name, request):
        lane = lanes.get()
        try:
            def create(files):
                return Workspace(lane).create(f"metrics-{next(numbers)}", files, LIMITS)

            return (record_blocked if name == "blocked" else record_run)(create, name, request, runner, files)
        finally:
            lanes.put(lane)

    with ThreadPoolExecutor(PARALLEL) as pool:
        started = {name: [pool.submit(task, name, request) for request in plan.get(name, [])] for name in PLAN}
        done, pending = wait(itertools.chain.from_iterable(started.values()), return_when=FIRST_EXCEPTION)
        for future in pending:
            future.cancel()  # One failed run is enough to know that the check cannot finish.
        for future in done:
            future.result()
        parts = {name: [future.result() for future in futures] for name, futures in started.items()}
    return sealed(pack({"kind": "recorded_local_execution", "generated_utc": utc_now(), "host": {"code": HOST_DIGEST}, **parts}))


# Lists of rows in the output of a run. Most of them say the same as another one.
ROWS = {"pages", "moves", "refunds", "cohort_day", "cohort_total", "refund", "differences"}


def pack(evidence):
    """Store each row, each list of rows and each exported file once, and refer to it by its number."""
    pool = {}

    def share(value):
        return pool.setdefault(canonical(value), len(pool))

    def shorten(name, value):
        return share(list(map(share, value))) if name in ROWS else share(value) if name == "text" else value

    packed = {part: [{**run, "datasets": {
        name: [{field: shorten(field, value) for field, value in row.items()} for row in run["datasets"][name]]
        for name in ("builds", "reports", "exports")}} for run in evidence[part]] for part in PLAN if part != "blocked"}
    return {**evidence, **packed, "pool": list(map(json.loads, pool))}


def unpack(evidence):
    pool = list(map(json.dumps, evidence["pool"]))

    def value_of(name, value):
        if name in ROWS:
            return [json.loads(pool[number]) for number in json.loads(pool[value])]
        return json.loads(pool[value]) if name == "text" else value

    unpacked = {part: [{**run, "datasets": {
        name: [{field: value_of(field, value) for field, value in row.items()} for row in rows]
        for name, rows in run["datasets"].items()}} for run in evidence[part]] for part in PLAN if part != "blocked"}
    return {name: value for name, value in {**evidence, **unpacked}.items() if name != "pool"}


def sealed(evidence):
    """Add a digest of everything. It reveals an edit by hand or a bad merge.

    It is no signature, so it cannot stop somebody who computes it again.
    """
    content = {name: value for name, value in evidence.items() if name != "digest"}
    return {**content, "digest": digest(canonical(content).encode("ascii"))}


# Reading the evidence

def named(request):
    return ", ".join(f"{name}={value}" for name, value in request.items() if name != "mode") or "safe"


def is_safe(request):
    return SAFE.items() <= {**SETTINGS, **request}.items()


def told(run):
    """Tell the stories of a run apart. All of them share the first two builds."""
    found = steps(run["datasets"])
    if len(found) != 2 + 2 * len(CASES):
        raise ValueError(f"{named(run['request'])}: the run performed {len(found)} builds.")
    return [(chosen, [*found[:2], *found[2 + 2 * case:4 + 2 * case]]) for case, chosen in enumerate(CASES)]


def stories(evidence, *parts):
    """Yield every story of the safe definition with its name, its steps and the raw rows behind each step."""
    for part in parts:
        for run in evidence[part]:
            if not is_safe(run["request"]):
                continue
            if part == "histories":
                pages, _, refunds = larger_input(run["request"]["seed"])
                yield named(run["request"]), with_raw_rows(steps(run["datasets"]), pages, refunds)
            else:
                for chosen, story in told(run):
                    yield f"{named(run['request'])}, {named(chosen)}", with_raw_rows(story, *raw_rows(project_files(), chosen))


def same(rows, others):
    """Compare rows in any order. The number of the build says when a row was computed, not what it says."""
    return lines(rows, ("build",)) == lines(others, ("build",))


def rows_in(file):
    """Return the rows of an exported file, or a sentence about a file that nobody can read."""
    try:
        return read_export(file["text"]), None
    except ValueError as error:
        return [], f"the file of {file['clock']} ({file['export']}) cannot be read. {error}"


def performed(builds):
    return [(build["first_load"], build["last_load"], build["full_refresh"]) for build in builds]


# Checks. Each one yields a sentence for every problem that it finds. They judge what is there, and validate_evidence()
# makes sure that nothing is missing.

def both_reports_agree(evidence):
    """The gate of this stage: every day and every total of every cohort, after every build."""
    for name, story in stories(evidence, "designs"):
        done = []
        for build, report, files, _, _ in story:
            done.append(build)
            for (clock, export), file in files.items():
                rows, problem = rows_in(file)
                if problem:
                    yield f"{name}, build {build['build']}: {problem}"
                if export == "replace" and (file["differences"] or differences(report["cohort_day"], rows)):
                    yield f"{name}, build {build['build']}: the file of {clock} says something else than SQL."
            if sorted(files) != sorted(JOBS):
                yield f"{name}, build {build['build']}: other jobs have exported the cohorts: {sorted(files)}."
        if performed(done) != [(*loads, False) for loads in STORY]:
            yield f"{name}: the run performed other builds: {performed(done)}."


def problems_of(build, report, files, pages, refunds):
    """Compare both reports after one build with the tables that the raw rows lead to."""
    right = expected(pages, refunds)
    for table, rows in right.items():
        if not same(report[table], rows):
            yield f"SQL is wrong in {table}."
    for (clock, export), file in files.items():
        rows, problem = rows_in(file)
        if export == "replace" and (problem or not same(rows, right["cohort_day"])):
            yield problem or f"the file of {clock} is wrong."
        if export == "replace" and any(row["build"] != build["build"] for row in [*rows, *report["cohort_day"]]):
            yield f"a row of {clock} or of SQL names another build."


def both_reports_match_the_raw_rows(evidence):
    for name, story in stories(evidence, "designs"):
        for step in story:
            for problem in problems_of(*step):
                yield f"{name}, build {step[0]['build']}: {problem}"
        if "split_refund=True, late_refund=True" in name:
            left = {cohort: {row["day_number"]: row["net_points"] for row in rows} for cohort, rows in itertools.groupby(
                sorted(step[1]["cohort_day"], key=lambda row: row["cohort_day"]), key=lambda row: row["cohort_day"])}
            if left != LEFT:
                yield f"{name}: the cohorts keep other points than on paper: {left}."


def late_refund_changes_only_the_day_of_its_award(evidence):
    """Compare each story with the one in which the refund never came. Refunds in one part and in two must be the same."""
    for run in evidence["designs"]:
        if not is_safe(run["request"]):
            continue
        ends = {tuple(chosen.values()): story[-1][1]["cohort_day"] for chosen, story in told(run)}
        for split in (True, False):
            changed = sorted((row["cohort_day"], str(row["day_number"]), row["metric"], row["in_sql"], row["in_file"])
                             for row in differences(ends[split, False], ends[split, True]))
            wanted = sorted(("2026-01-04", day, metric, before, after) for day, metric, before, after in (
                ("0", "refunded_points", 0, 4), ("0", "net_points", 4, 0),
                ("None", "refunded_points", 1, 5), ("None", "net_points", 12, 8)))
            if changed != wanted:
                yield f"split_refund={split}: the late refund changed {changed}."
        for late in (True, False):
            if not same(ends[True, late], ends[False, late]):
                yield f"late_refund={late}: two parts of a refund count for something else than one."


def days_do_not_follow_the_clock(evidence):
    """Export the same cohorts on five clocks. The unsafe definition shows that these clocks really differ."""
    unsafe = []
    for run in evidence["histories"]:
        pages, _, refunds = larger_input(run["request"]["seed"])
        for build, report, files, *seen in with_raw_rows(steps(run["datasets"]), pages, refunds):
            name = f"{named(run['request'])}, build {build['build']}"
            if sorted(clock for clock, _ in files) != sorted(AHEAD):
                yield f"{name}: other clocks have exported the cohorts: {sorted(files)}."
            if is_safe(run["request"]):
                if len({file["text"] for file in files.values()}) != 1:
                    yield f"{name}: the clock of a computer changed its file."
                continue
            for (clock, _), file in files.items():
                rows, problem = rows_in(file)
                if problem or not same(rows, expected(*seen, AHEAD[clock])["cohort_day"]):
                    yield f"{name}: {problem or f'the file of {clock} does not show the days of its own clock.'}"
            unsafe.append(len({file["text"] for file in files.values()}))
    if evidence["histories"] and unsafe and max(unsafe) < len(AHEAD):
        yield "No build shows that all clocks differ."


def on_paper(through, clock, settings):
    """Work out on paper which numbers a report shows after the loads up to this one. No program under test takes part.

    Return the players, awards, points and refunded points of each cohort and day in January.
    """
    awards = {name: [player, day, points] for name, (load, player, day, points) in AWARDS.items() if load <= through}
    taken_back = {name: points for name, load, points in (("F", 9, 1), ("H", 10, 5), ("D", 11, 4))
                  if load <= through and (name != "D" or settings["late_refund"])}
    if settings["day"] == "session" and clock == "istanbul":
        awards["D"][1] = 5  # 23:59:30 in UTC is 02:59:30 on the next day in Istanbul. No other award is so late in the day.
    if settings["refunds"] == "drop_award" and "D" in taken_back:
        del awards["D"]
    cohorts = {player: min(day for other, day, _ in awards.values() if other == player) for player, _, _ in awards.values()}
    cells = {}
    for name, (player, day, points) in awards.items():
        # An award that was refunded in two parts is there twice, if somebody joins the parts first.
        copies = 2 if settings["refunds"] == "join_first" and settings["split_refund"] and name == "H" else 1
        cell = cells.setdefault((cohorts[player], day), [set(), 0, 0, 0])
        cell[0].add(player)
        for place, value in enumerate((copies, copies * points), 1):
            cell[place] += value
        late = settings["refunds"] == "arrival_day" and name == "D"
        cells.setdefault((cohorts[player], 8 if late and name in taken_back else day), [set(), 0, 0, 0])[3] += taken_back.get(name, 0)
    return {place: (len(players), *numbers) for place, (players, *numbers) in cells.items()}


def predicted_file(clock, export, settings):
    """Work out on paper what the file holds after the last build, with the build that has written each row."""
    file = {}
    for build, (_, last) in enumerate(STORY, 1):
        rows = {place: (*numbers, build) for place, numbers in on_paper(last, clock, settings).items()}
        if export == "append":
            newest = max((day for _, day in file), default=0)
            rows = {**file, **{place: row for place, row in rows.items() if place[1] > newest}}
        file = rows
    return file


def as_on_paper(rows):
    """Bring the rows of a report into the form of the prediction."""
    return {(int(row["cohort_day"][8:]), int(row["cohort_day"][8:]) + row["day_number"]): (
        *(row[name] for name in NUMBERS[:4]), row["build"]) for row in rows}


def outcomes(evidence):
    """Say for each of the 128 combinations whether SQL is right, whether the file is right, and whether they agree."""
    for run in evidence["designs"]:
        for chosen, story in told(run):
            build, report, files = story[-1]
            for (clock, export), file in files.items():
                settings = {**{name: run["request"][name] for name in SAFE}, **chosen, "clock": clock, "export": export}
                right = expected(*raw_rows(project_files(), chosen))["cohort_day"]
                yield settings, build, report["cohort_day"], file, right


def outcome_table(evidence):
    """Name the outcome of each combination for the page: which reports are wrong, and whether they agree."""
    table = []
    for settings, _, report, file, right in outcomes(evidence):
        sql, exported = same(report, right), same(rows_in(file)[0], right)
        found = ("right" if exported else "file") if sql else "sql" if exported else "apart" if file["differences"] else "both"
        table.append({**settings, "found": found})
    return table


def every_design_ends_as_predicted(evidence):
    """Unsafe designs must fail in exactly the way that theory says. Otherwise nobody could trust the comparison."""
    for settings, build, report, file, _ in outcomes(evidence):
        last = STORY[-1][1]
        if as_on_paper(report) != {place: (*row, build["build"]) for place, row in on_paper(last, "utc", settings).items()}:
            yield f"{named(settings)}: SQL does not end as predicted."
        rows, problem = rows_in(file)
        if problem or as_on_paper(rows) != predicted_file(settings["clock"], settings["export"], settings):
            yield f"{named(settings)}: {problem or 'the file does not end as predicted.'}"


def reconciliation_names_every_difference(evidence):
    """The project compares both reports itself. It must name each number that differs, and nothing else."""
    silent = Counter()
    for part in ("designs", "histories", "repeats"):
        for run in evidence[part]:
            for build, report, files in steps(run["datasets"]):
                for (clock, export), file in files.items():
                    if lines(file["differences"]) != lines(differences(report["cohort_day"], rows_in(file)[0])):
                        yield f"{named(run['request'])}, step {build['step']}: it names other differences for {clock} ({export})."
    for _, _, report, file, right in outcomes(evidence):
        wrong = [not same(rows, right) for rows in (report, rows_in(file)[0])]
        silent[all(wrong) and not file["differences"]] += 1
    if len(evidence["designs"]) == len(PLAN["designs"]) and not silent[True]:
        yield "No recorded design is wrong in both reports, so nothing shows that their agreement is not enough."


def every_wrong_report_is_noticed(evidence):
    """The tests of the project must notice each wrong SQL report. The reconciliation then finds each wrong file."""
    for run in evidence["designs"]:
        for chosen, story in told(run):
            for build, report, files, *seen in with_raw_rows(story, *raw_rows(project_files(), chosen)):
                right, name = expected(*seen)["cohort_day"], f"{named({**run['request'], **chosen})}, build {build['build']}"
                wrong, must_fail = not same(report["cohort_day"], right), failing_tests(report["cohort_day"], right)
                if build["failed_tests"] != must_fail or wrong != bool(must_fail):
                    yield f"{name}: the tests {build['failed_tests']} failed instead of {must_fail}."
                if build["tests"] < TESTS:
                    yield f"{name}: dbt ran only {build['tests']} of {TESTS} tests."
                for (clock, export), file in files.items():
                    if not same(rows_in(file)[0], right) and not wrong and not file["differences"]:
                        yield f"{name}: nobody notices the wrong file of {clock} ({export})."


def larger_feeds_are_right_after_every_build(evidence):
    for run in evidence["histories"]:
        request, manifest = run["request"], run["attempt"]["manifest"]
        if manifest["input"]["files"] != {name: digest(body) for name, body in input_of("histories", request).items()}:
            yield f"{named(request)}: the run read another input."
        pages, _, _ = larger_input(request["seed"])
        planned = [(build["first_load"], build["last_load"], build.get("full_refresh", False))
                   for build in history_of(request, len(pages))]
        if performed(run["datasets"]["builds"]) != planned:
            yield f"{named(request)}: the run performed other builds."
    for name, story in stories(evidence, "histories"):
        for step in story:
            for problem in problems_of(*step):
                yield f"{name}, build {step[0]['build']}: {problem}"
            if step[0]["failed_tests"] or step[0]["tests"] < TESTS:
                yield f"{name}, build {step[0]['build']}: dbt ran {step[0]['tests']} tests, and {step[0]['failed_tests']} failed."


def points_match_the_ingestion(evidence):
    """The ingestion stage counts awards and points with its own SQL, from the same pages."""
    for name, story in stories(evidence, "designs", "histories"):
        for build, report, _, pages, _ in story:
            counted = [sum(found) for found in zip((0, 0), *replayed(tuple(page["body"] for page in pages)).values())]
            reported = [sum(row[metric] for row in report["cohort_total"]) for metric in ("awards", "gross_points")]
            if counted != reported:
                yield f"{name}, build {build['build']}: the cohorts hold {reported} awards and points instead of {counted}."


def order_and_repetition_change_nothing(evidence):
    """Fill the raw tables in another order and start each job twice. Every report must say the same, byte for byte."""
    for run in evidence["designs"]:
        if not is_safe(run["request"]):
            continue
        for other in evidence["repeats"]:
            for (build, report, files), (again, repeated, copies) in zip(steps(run["datasets"]), steps(other["datasets"]), strict=True):
                if report != repeated or {job: file["text"] for job, file in files.items()} != {
                        job: file["text"] for job, file in copies.items()}:
                    yield f"Step {build['step']}: another order or a second start of the jobs changed a report."
                if {file["starts"] for file in copies.values()} != {2} or {file["starts"] for file in files.values()} != {1}:
                    yield f"Step {build['step']}: nobody started the jobs twice."
                if any(build[name] == again[name] or sorted(build[name]) != sorted(again[name]) for name in ("pages", "moves", "refunds")):
                    yield f"Step {build['step']}: the raw rows lay there in the same order, or some of them were missing."


def problem_publishes_nothing(evidence):
    """Readers must keep the report of the run before, and it must be the right one."""
    right = expected(*raw_rows(project_files(), dict.fromkeys(SURPRISES, True)))
    wanted = ("Build 4 is not published, because the file and the SQL report differ in 4 numbers.",
              "Build 4 is not published, because it failed refunds_stay_on_the_day_of_their_award.")
    for run, message in zip(evidence["blocked"], wanted):
        if run["attempt"]["reason"] != "The program exited with status 1." or run["errors"] != [f"RuntimeError: {message}"]:
            yield f"{named(run['request'])}: the run did not stop at the problem: {run['attempt']['reason']} {run['errors']}"
        if run["after"] != run["before"] or run["before"] == run["attempt"]["manifest"]["run_id"]:
            yield f"{named(run['request'])}: readers saw another snapshot after the failed run."
        if run["left"]["differences"] or not all(same(run["left"][table], rows) for table, rows in right.items()):
            yield f"{named(run['request'])}: the report that readers still have is wrong."


CHECKS = {
    both_reports_agree: "SQL and the exported file agree on every day and every total of every cohort",
    both_reports_match_the_raw_rows: "Both match a calculation from the raw rows, after every build",
    late_refund_changes_only_the_day_of_its_award: "A late refund changes the day of its award, and nothing else",
    days_do_not_follow_the_clock: "Five clocks export the same bytes, because a day is a UTC day",
    every_design_ends_as_predicted: "All 128 combinations end as predicted on paper",
    reconciliation_names_every_difference: "The reconciliation names exactly the numbers that differ",
    every_wrong_report_is_noticed: "Every wrong report is noticed, also when both make the same mistake",
    larger_feeds_are_right_after_every_build: "Larger feeds with all kinds of refunds are right after every build",
    points_match_the_ingestion: "The cohorts hold the awards and points that the ingestion stage has counted",
    order_and_repetition_change_nothing: "Another order of the raw rows and a second start of a job change nothing",
    problem_publishes_nothing: "A difference or a failed test leaves the last snapshot in place",
}


def assess(evidence):
    """Return the problems that each check finds."""
    return {check.__name__: list(check(evidence)) for check in CHECKS}


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    asked = {name: [entry["request"] for entry in evidence[name]] for name in PLAN}
    if evidence["kind"] != "recorded_local_execution" or canonical(asked) != canonical(PLAN):
        raise ValueError("Incomplete metrics evidence")
    if evidence != sealed(evidence):
        raise ValueError("Somebody edited the recorded metrics evidence")
    if evidence["host"]["code"] != HOST_DIGEST:
        raise ValueError(f"Older checks judged the metrics evidence. Record it again: {RECORD}")
    recorded, evidence = evidence, unpack(evidence)
    data, code = source_digests(project_files())
    run_ids = set()
    for name in PLAN:
        for run in evidence[name]:
            manifest = validate(run["attempt"]["manifest"])
            if (manifest["code"]["runner_digest"] != runs.RUNNER_DIGEST or manifest["code"]["digest"] != code
                    or installed_packages(manifest) != locked_packages()
                    or name != "histories" and manifest["input"]["files"] != data):
                raise ValueError(f"Metrics evidence describes older code, input or packages. Record it again: {RECORD}")
            if run["attempt"]["cleanup"] != TIDY:
                raise ValueError("A recorded metrics run was not cleaned up")
            if ({"seed": manifest["seed"], **manifest["parameters"]} != settings_of(run["request"])
                    or manifest["status"] != ("failed" if name == "blocked" else "succeeded")):
                raise ValueError(f"A manifest does not belong to its request: {run['request']}")
            if name != "blocked" and rows_digest(run["datasets"]) != manifest["output"]["digest"]:
                raise ValueError(f"Recorded rows were changed: {run['request']}")
            run_ids.add(manifest["run_id"])
    if len(run_ids) != sum(map(len, PLAN.values())):
        raise ValueError("One recorded run stands for several requests")
    for name, problems in assess(evidence).items():
        if problems:
            raise ValueError(f"Metrics evidence fails {name}: {problems[0]}")
    return recorded


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started = time.monotonic()
    runs.identity()
    try:
        with tempfile.TemporaryDirectory(prefix="studio-metrics-") as root:
            container.pin(container.RUNTIMES["dbt"])
            evidence = record(root)
        problems = assess(unpack(evidence))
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
    print(f"Verified {sum(map(len, PLAN.values()))} recorded runs in {time.monotonic() - started:.1f} s.")
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(evidence, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
