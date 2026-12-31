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
import re
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ingestion.acceptance import feed_file
from metrics import lab
from metrics.lab import BUILDS, CHOICES, MOVES, PAGES, REFUNDS, SURPRISES, raw_rows, read_lines, steps
from metrics.larger_feed import larger_history, larger_input
from metrics.reconcile import AHEAD, NUMBERS, differences, expected, failing_tests, numbers_of, read_export, with_raw_rows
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
            "fault": "none", "start_twice": False, "stop_on_failed_test": False}
GATE = {"stop_on_failed_test": True}  # With it, a run publishes nothing if a test fails or if its reports differ.
PLAN = {
    "designs": [{"mode": "every_refund", "day": day, "refunds": refunds}
                for day in CHOICES["day"] for refunds in CHOICES["refunds"]],
    "histories": [*({"mode": "every_clock", "seed": seed} for seed in range(1, 4)),
                  {"mode": "every_clock", "seed": 1, "day": "session"}],
    "repeats": [{"mode": "every_refund", "seed": 7, "start_twice": True}],
    # The page starts such runs. Between them, every choice takes another value than in the run before a problem.
    "stories": [{"day": "session", "export": "append", "split_refund": False},
                {"clock": "utc", "refunds": "join_first", "late_refund": False}],
    "blocked": [{"mode": "every_clock", "export": "append", **GATE}, {"refunds": "join_first", **GATE},
                {"refunds": "drop_award", **GATE}, *({"fault": fault, **GATE} for fault in ("gross_total", "split_row", "half_point"))],
}
# How the log of each blocked run must end. The README promises these sentences to programs that read the log.
SENTENCES = ("Build 4 is not published, because the file and the SQL report differ in 20 numbers.",
             "Build 3 is not published, because it failed cohorts_add_up, each_day_shows_its_awards.",
             "Build 4 is not published, because it failed cohorts_add_up, cohorts_start_with_the_first_award, "
             "each_day_shows_its_awards, refunds_stay_on_the_day_of_their_award.",
             "Build 2 is not published, because the file and the SQL report differ in 1 number.",
             *["The reports after build 1 cannot be read."] * 2)
CONTAINERS = sum(map(len, PLAN.values())) + len(PLAN["blocked"])  # Each blocked run comes after one that may publish.
PARALLEL = 3
STORY = [(1, 8), (9, 9), (10, 10), (11, 11)]  # the first and the last load of each build
CASES = [dict(zip(SURPRISES, values)) for values in itertools.product((True, False), repeat=len(SURPRISES))]
JOBS = list(itertools.product(CHOICES["clock"], CHOICES["export"]))
TESTS = 29  # of the dbt project, with those of the warehouse stage. No recorded design can show that a removed one is missing.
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
    """Publish right reports through the gate. Then let a problem stop the next run, and read what is still there."""
    project = create(files)
    before = require(perform(project, GATE, runner))
    attempt = perform(project, request, runner)
    said = [line for line in attempt["log"].splitlines() if line.strip()][-1:]
    return {"request": request, "attempt": brief(attempt), "said": said, "before": brief(before), "after": project.current(),
            "datasets": project.snapshot()[2]}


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


# What a run says after each build, and the lists of rows in there. Most of them say the same as another one.
STEPS = {"builds", "reports", "exports"}
ROWS = {"pages", "moves", "refunds", "cohort_day", "cohort_total", "refund", "differences"}
TABLES = ("cohort_day", "cohort_total", "refund")  # of the SQL report. A run of one story publishes the last ones once more.


def pack(evidence):
    """Store each row, each list of rows and each exported file once, and refer to it by its number."""
    pool = {}

    def share(value):
        return pool.setdefault(canonical(value), len(pool))

    def shorten(name, value):
        return share(list(map(share, value))) if name in ROWS else share(value) if name == "text" else value

    packed = {part: [{**run, "datasets": {
        name: [{field: shorten(field, value) for field, value in row.items()} for row in rows] if name in STEPS else rows
        for name, rows in run["datasets"].items()}} for run in evidence[part]] for part in PLAN}
    return {**evidence, **packed, "pool": list(map(json.loads, pool))}


def unpack(evidence):
    pool = list(map(json.dumps, evidence["pool"]))

    def value_of(name, value):
        if name in ROWS:
            return [json.loads(pool[number]) for number in json.loads(pool[value])]
        return json.loads(pool[value]) if name == "text" else value

    unpacked = {part: [{**run, "datasets": {
        name: [{field: value_of(field, value) for field, value in row.items()} for row in rows] if name in STEPS else rows
        for name, rows in run["datasets"].items()}} for run in evidence[part]] for part in PLAN}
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
    """Whether SQL has the right definition. What a job makes of it is another question."""
    return SAFE.items() <= {**SETTINGS, **request}.items()


def told(run):
    """Tell the stories of a run apart. All of them share the first two builds."""
    found = steps(run["datasets"])
    return [(chosen, [*found[:2], *found[2 + 2 * case:4 + 2 * case]]) for case, chosen in enumerate(CASES)]


def chosen_in(request):
    """Return the ways in which the refunds arrive in a run of one story."""
    return {name: {**SETTINGS, **request}[name] for name in SURPRISES}


def every_story(evidence, *parts):
    """Yield every story of every run: its name, its settings, and its steps with the raw rows that the warehouse has read by then."""
    for part in parts or PLAN:
        for run in evidence[part]:
            # The rows of a stopped run come from the one before it.
            request = GATE if part == "blocked" else run["request"]
            found = told(run) if part in ("designs", "repeats") else [(chosen_in(request), steps(run["datasets"]))]
            for chosen, story in found:
                raw = raw_rows(project_files(), chosen) if part != "histories" else larger_input(request["seed"])[::2]
                about = {**run["request"], **(chosen if part != "histories" else {})}
                yield f"{part}, {named(about)}", {**SETTINGS, **request, **chosen}, with_raw_rows(story, *raw)


def safe_stories(evidence, *parts):
    return ((name, story) for name, settings, story in every_story(evidence, *parts) if is_safe(settings))


def same(rows, others):
    """Compare rows in any order. The number of the build says when a row was computed, not what it says."""
    return lines(rows, ("build",)) == lines(others, ("build",))


def stamped(rows, right, build):
    """Say whether rows are right and name the build that has computed them."""
    return lines(rows) == lines({**row, "build": build["build"]} for row in right)


def rows_in(file):
    """Return the rows of an exported file, or a sentence about a file that nobody can read."""
    try:
        return read_export(file["text"]), None
    except ValueError as error:
        return [], f"the file of {file['clock']} ({file['export']}) cannot be read. {error}"


def marked(pages, moves, refunds):
    """Name each raw row as the supervisor does: by its load and the beginning of a digest."""
    fields = {"pages": ("cursor", "body"), "moves": ("move_id", "player", "team", "moved_at", "ingested_at"),
              "refunds": ("refund_id", "event_id", "points", "refunded_at", "ingested_at")}
    texts = {name: [(row["load"], " ".join(str(row[field]) for field in fields[name] if row[field] is not None)) for row in rows]
             for name, rows in (("pages", pages), ("moves", moves), ("refunds", refunds))}
    return {name: sorted([load, digest(text.encode())[7:19]] for load, text in rows) for name, rows in texts.items()}


def planned(part, request):
    """Say what a run must hold: its builds, the raw rows that each of them has found, and the jobs after each build."""
    if part == "histories":
        rows = larger_input(request["seed"])
        builds = [(number, build["first_load"], build["last_load"], build.get("full_refresh", False))
                  for number, build in enumerate(history_of(request, len(rows[0])), 1)]
        clocks = AHEAD if request["mode"] == "every_clock" else [request["clock"]]
        return builds, [marked(*rows)] * len(builds), [(clock, request["export"]) for clock in clocks]
    moves = read_lines(project_files()[MOVES])

    def offered(chosen):
        pages, refunds = raw_rows(project_files(), chosen)
        return marked(pages, moves, refunds)

    story = [(number, *loads, False) for number, loads in enumerate(STORY, 1)]
    if request["mode"] == "story":
        return story, [offered(chosen_in(request))] * len(story), [(request["clock"], request["export"])]
    first = [offered(CASES[0])] * 2
    return [*story[:2], *story[2:] * len(CASES)], [*first, *(offered(chosen) for chosen in CASES for _ in story[2:])], JOBS


# Checks. Each one yields a sentence for every problem that it finds. The first one makes sure that the others see everything.

def every_run_is_complete(evidence):
    """Each run must hold every build, every report and every file once. Otherwise another check could pass by seeing less."""
    for part in PLAN:
        for run in evidence[part]:
            datasets, name = run["datasets"], f"{part}, {named(run['request'])}"
            request = {**SETTINGS, **(GATE if part == "blocked" else run["request"])}
            builds, raw, jobs = planned(part, request)
            numbers = range(1, len(builds) + 1)
            found = [(build["step"], build["build"], build["first_load"], build["last_load"], build["full_refresh"])
                     for build in datasets["builds"]]
            if canonical(found) != canonical([(step, *build) for step, build in zip(numbers, builds)]):
                yield f"{name}: the run performed other builds: {found}."
            if [{rows: sorted(build[rows]) for rows in ("pages", "moves", "refunds")} for build in datasets["builds"]] != raw:
                yield f"{name}: a build did not find exactly the raw rows of its input."
            if [report["step"] for report in datasets["reports"]] != [*numbers]:
                yield f"{name}: not every build has its report."
            starts = 2 if request["start_twice"] else 1
            if Counter((file["step"], file["clock"], file["export"], file["starts"]) for file in datasets["exports"]) != Counter(
                    (step, *job, starts) for step in numbers for job in jobs):
                yield f"{name}: other jobs have exported the cohorts, or a file is missing."
            if jobs is JOBS and canonical([{fact: build.get(fact) for fact in SURPRISES} for build in datasets["builds"][2:]]) != canonical(
                    [chosen for chosen in CASES for _ in STORY[2:]]):
                yield f"{name}: the run tells other stories."
            files = sorted(datasets["exports"], key=lambda file: file["step"])
            last = {**dict(*files[-1:]), **dict(*datasets["reports"][-1:])} if request["mode"] == "story" else {}
            beside, wanted = ({table: lines(rows[table]) for table in (*TABLES, "differences") if table in rows} for rows in (datasets, last))
            if beside != wanted:
                yield f"{name}: the tables beside the builds are not those of the last build."


def both_reports_agree(evidence):
    """The gate of this stage: every day and every total of every cohort, after every build."""
    for name, story in safe_stories(evidence):
        for build, report, files, _, _ in story:
            for (clock, export), file in files.items():
                rows, problem = rows_in(file)
                if problem:
                    yield f"{name}, build {build['build']}: {problem}"
                if export == "replace" and (file["differences"] or differences(report, rows)):
                    yield f"{name}, build {build['build']}: the file of {clock} says something else than SQL."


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
    for name, story in safe_stories(evidence):
        for step in story:
            for problem in problems_of(*step):
                yield f"{name}, build {step[0]['build']}: {problem}"
        if "split_refund=True, late_refund=True" in name:
            left = {}
            for row in step[1]["cohort_day"]:
                left.setdefault(row["cohort_day"], {})[row["day_number"]] = row["net_points"]
            if left != LEFT:
                yield f"{name}: the cohorts keep other points than on paper: {left}."


def late_refund_changes_only_the_day_of_its_award(evidence):
    """Compare each story with the one in which the refund never came. Refunds in one part and in two must be the same."""
    for run in evidence["designs"]:
        if not is_safe(run["request"]):
            continue
        ends = {tuple(chosen.values()): story[-1][1] for chosen, story in told(run)}
        numbers = {way: numbers_of(end["cohort_day"], end["cohort_total"]) for way, end in ends.items()}
        for split in (True, False):
            never, late = numbers[split, False], numbers[split, True]
            changed = in_order((cohort, str(day), metric, never.get((cohort, day, metric)), late.get((cohort, day, metric)))
                               for cohort, day, metric in never.keys() | late.keys()
                               if never.get((cohort, day, metric)) != late.get((cohort, day, metric)))
            wanted = in_order(("2026-01-04", day, metric, [before], [after]) for day, metric, before, after in (
                ("0", "refunded_points", 0, 4), ("0", "net_points", 4, 0),
                ("None", "refunded_points", 1, 5), ("None", "net_points", 12, 8)))
            if changed != wanted:
                yield f"split_refund={split}: the late refund changed {changed}."
        for late in (True, False):
            if any(not same(ends[True, late][table], ends[False, late][table]) for table in ("cohort_day", "cohort_total")):
                yield f"late_refund={late}: two parts of a refund count for something else than one."


def days_do_not_follow_the_clock(evidence):
    """Export the same cohorts on five clocks. The unsafe definition shows that these clocks really differ."""
    unsafe = []
    for name, settings, story in every_story(evidence, "histories"):
        for build, report, files, *seen in story:
            about, contents = f"{name}, build {build['build']}", {canonical(lines(rows_in(file)[0])) for file in files.values()}
            right = expected(*seen)
            if not stamped(report["cohort_day"], right["cohort_day"], build) or any(not same(report[table], right[table]) for table in TABLES[1:]):
                yield f"{about}: SQL does not show the days of UTC."  # The warehouse itself is in UTC.
            if is_safe(settings):
                if len(contents) != 1:
                    yield f"{about}: the clock of a computer changed what its file says."
                continue
            unsafe.append(len(contents))
            for (clock, _), file in files.items():
                rows, problem = rows_in(file)
                if problem or not stamped(rows, expected(*seen, AHEAD[clock])["cohort_day"], build):
                    yield f"{about}: {problem or f'the file of {clock} does not show the days of its own clock.'}"
    if unsafe and max(unsafe) < len(AHEAD):
        yield "No build shows that all clocks differ."


def on_paper(through, clock, settings):
    """Work out on paper which numbers a report shows after the loads up to this one. No program under test takes part.

    Return the players, the awards, their points, those that were refunded and those that are left, for each cohort and day in
    January.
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
    return {place: (len(players), awards, gross, refunded, gross - refunded) for place, (players, awards, gross, refunded) in cells.items()}


def totals_on_paper(cells):
    """Add up the days of each cohort. Its players are those of its first day, and the ratio comes last."""
    totals = {}
    for cohort in {cohort for cohort, _ in cells}:
        sums = [sum(numbers[place] for (other, _), numbers in cells.items() if other == cohort) for place in range(1, 5)]
        players = cells[cohort, cohort][0]
        totals[f"2026-01-{cohort:02}"] = (players, *sums, sums[-1] / players)
    return totals


def predicted_files(clock, export, settings):
    """Work out on paper what the file holds after each build, with the build that has written each row."""
    file, files = {}, []
    for build, (_, last) in enumerate(STORY, 1):
        rows = {place: (*numbers, build) for place, numbers in on_paper(last, clock, settings).items()}
        if export == "append":
            newest = max((day for _, day in file), default=0)
            rows = {**file, **{place: row for place, row in rows.items() if place[1] > newest}}
        file = rows
        files.append(file)
    return files


def in_order(rows):
    """Sort rows by their text. A changed project can report an empty value, and Python does not compare that with a number."""
    return sorted(rows, key=repr)


def dated(cells):
    """Name the days on paper as the reports do: by the whole date of the cohort and the number of the day."""
    return in_order(((f"2026-01-{cohort:02}", day - cohort), tuple(numbers)) for (cohort, day), numbers in cells.items())


def as_on_paper(rows):
    """Bring the rows of a report into the form of the prediction. A row that is there twice stays there twice."""
    return in_order(((row["cohort_day"], row["day_number"]), (*(row[name] for name in NUMBERS), row["build"])) for row in rows)


def outcomes(evidence):
    """Say for each of the 128 combinations whether SQL is right, whether the file is right, and whether they agree."""
    for run in evidence["designs"]:
        for chosen, story in told(run):
            build, report, files = story[-1]
            for (clock, export), file in files.items():
                settings = {**{name: run["request"][name] for name in SAFE}, **chosen, "clock": clock, "export": export}
                yield settings, build, report, file, expected(*raw_rows(project_files(), chosen))


def outcome_table(evidence):
    """Name the outcome of each combination for the page: which reports are wrong, and whether they agree."""
    table = []
    for settings, _, report, file, right in outcomes(evidence):
        sql = all(same(report[name], right[name]) for name in ("cohort_day", "cohort_total"))
        exported = same(rows_in(file)[0], right["cohort_day"])
        found = ("right" if exported else "file") if sql else "sql" if exported else "apart" if file["differences"] else "both"
        table.append({**settings, "found": found})
    return table


def every_design_ends_as_predicted(evidence):
    """Unsafe designs must fail in exactly the way that theory says, build by build. Otherwise nobody could trust the comparison."""
    for name, settings, story in every_story(evidence, "designs", "repeats", "stories"):
        on_file = {job: predicted_files(*job, settings) for job in JOBS}
        for place, ((_, last), (build, report, files, *seen)) in enumerate(zip(STORY, story, strict=True)):
            about, paper = f"{name}, build {build['build']}", on_paper(last, "utc", settings)
            if as_on_paper(report["cohort_day"]) != dated({day: (*row, build["build"]) for day, row in paper.items()}):
                yield f"{about}: the days of SQL are not as predicted."
            if in_order((row["cohort_day"], (*(row[metric] for metric in NUMBERS), row["net_points_per_player"]))
                        for row in report["cohort_total"]) != in_order(totals_on_paper(paper).items()):
                yield f"{about}: the totals of SQL are not as predicted."
            if not same(report["refund"], expected(*seen)["refund"]):  # No design of the exercise changes them.
                yield f"{about}: SQL counts other refunds than the raw rows."
            for (clock, export), file in files.items():
                rows, problem = rows_in(file)
                if problem or as_on_paper(rows) != dated(on_file[clock, export][place]):
                    yield f"{about}: {problem or f'the file of {clock} ({export}) is not as predicted.'}"


def reconciliation_names_every_difference(evidence):
    """The project compares both reports itself. It must name each number that differs, and nothing else."""
    silent = Counter()
    for name, _, story in every_story(evidence):
        for build, report, files, *_ in story:
            for (clock, export), file in files.items():
                if lines(file["differences"]) != lines(differences(report, rows_in(file)[0])):
                    yield f"{name}, step {build['step']}: it names other differences for {clock} ({export})."
    for _, _, report, file, right in outcomes(evidence):
        wrong = [not same(rows, right["cohort_day"]) for rows in (report["cohort_day"], rows_in(file)[0])]
        silent[all(wrong) and not file["differences"]] += 1
    if len(evidence["designs"]) == len(PLAN["designs"]) and not silent[True]:
        yield "No recorded design is wrong in both reports, so nothing shows that their agreement is not enough."


def every_wrong_report_is_noticed(evidence):
    """The tests of the project must notice each wrong SQL report. The reconciliation then finds each wrong file."""
    for name, _, story in every_story(evidence):
        for build, report, files, *seen in story:
            about, right = f"{name}, build {build['build']}", expected(*seen)
            wrong, must_fail = not same(report["cohort_day"], right["cohort_day"]), failing_tests(report, right)
            if build["failed_tests"] != must_fail or wrong != bool(must_fail):
                yield f"{about}: the tests {build['failed_tests']} failed instead of {must_fail}."
            if build["tests"] < TESTS:
                yield f"{about}: dbt ran only {build['tests']} of {TESTS} tests."
            for (clock, export), file in files.items():
                if not same(rows_in(file)[0], right["cohort_day"]) and not wrong and not file["differences"]:
                    yield f"{about}: nobody notices the wrong file of {clock} ({export})."


def larger_feeds_are_right_after_every_build(evidence):
    for run in evidence["histories"]:
        request, manifest = run["request"], run["attempt"]["manifest"]
        if manifest["input"]["files"] != {name: digest(body) for name, body in input_of("histories", request).items()}:
            yield f"{named(request)}: the run read another input."
    for name, story in safe_stories(evidence, "histories"):
        for step in story:
            for problem in problems_of(*step):
                yield f"{name}, build {step[0]['build']}: {problem}"


def points_match_the_ingestion(evidence):
    """The ingestion stage counts awards and points with its own SQL, from the same pages."""
    for name, story in safe_stories(evidence):
        for build, report, _, pages, _ in story:
            counted = [sum(found) for found in zip((0, 0), *replayed(tuple(page["body"] for page in pages)).values())]
            reported = [sum(row[metric] or 0 for row in report["cohort_total"]) for metric in ("awards", "gross_points")]
            if counted != reported:
                yield f"{name}, build {build['build']}: the cohorts hold {reported} awards and points instead of {counted}."


def order_and_repetition_change_nothing(evidence):
    """Fill the raw tables in another order and start each job twice. Every report must say the same, in any order of its rows."""
    def said(report, files):
        return [{table: lines(report[table]) for table in TABLES}, {job: lines(rows_in(file)[0]) for job, file in files.items()}]

    for run in evidence["designs"]:
        if not is_safe(run["request"]):
            continue
        for other in evidence["repeats"]:
            for (build, report, files), (again, repeated, copies) in zip(steps(run["datasets"]), steps(other["datasets"]), strict=True):
                if said(report, files) != said(repeated, copies):
                    yield f"Step {build['step']}: another order or a second start of the jobs changed a report."
                if any(build[name] == again[name] for name in ("pages", "moves", "refunds")):
                    yield f"Step {build['step']}: the raw rows lay there in the same order."


def problem_publishes_nothing(evidence):
    """Readers must keep the report of the run before, which has passed the same gate, and it must be the right one."""
    right = expected(*raw_rows(project_files(), CASES[0]))
    for run, sentence in zip(evidence["blocked"], SENTENCES):
        name, left = named(run["request"]), {**dict.fromkeys((*TABLES, "differences"), ()), **run["datasets"]}
        # Python puts the name of the error in front, with the module that defines it.
        said = len(run["said"]) == 1 and re.fullmatch(r"([\w.]+: )?" + re.escape(sentence), run["said"][0])
        if run["attempt"]["reason"] != "The program exited with status 1." or not said:
            yield f"{name}: the run did not stop at the problem: {run['attempt']['reason']} {run['said']}"
        if run["after"] != run["before"]["manifest"]["run_id"]:
            yield f"{name}: readers saw another snapshot after the failed run."
        if (left["differences"] or not all(same(left[table], rows) for table, rows in right.items())
                or {row["build"] for row in left["cohort_day"]} != {len(STORY)}):
            yield f"{name}: the report that readers still have is wrong."


CHECKS = {
    every_run_is_complete: "Every run holds all its builds, reports and files",
    both_reports_agree: "SQL and the exported file agree on every day and every total of every cohort",
    both_reports_match_the_raw_rows: "Both match a calculation from the raw rows, after every build",
    late_refund_changes_only_the_day_of_its_award: "A late refund changes the day of its award, and nothing else",
    days_do_not_follow_the_clock: "Five clocks export the same rows, because a day is a UTC day",
    every_design_ends_as_predicted: "All 128 combinations go as predicted on paper, build by build",
    reconciliation_names_every_difference: "The reconciliation names exactly the numbers that differ",
    every_wrong_report_is_noticed: "Every wrong report is noticed, also when both make the same mistake",
    larger_feeds_are_right_after_every_build: "Larger feeds with all kinds of refunds are right after every build",
    points_match_the_ingestion: "The cohorts hold the awards and points that the ingestion stage has counted",
    order_and_repetition_change_nothing: "Another order of the raw rows and a second start of a job change nothing",
    problem_publishes_nothing: "A difference or a failed test leaves the last snapshot in place",
}


def assess(evidence):
    """Return the problems that each check finds. Nobody can judge a run that is not complete, so then only the first one speaks."""
    if missing := list(every_run_is_complete(evidence)):
        return {every_run_is_complete.__name__: missing}
    return {check.__name__: list(check(evidence)) for check in CHECKS}


def moment(text, form="%Y-%m-%dT%H:%M:%S.%fZ"):
    """Read a time in the form that the runner writes. Raise a ValueError if there is no such time."""
    found = datetime.strptime(str(text), form)
    if found.strftime(form) != text:
        raise ValueError(f"{text} is no time of the runner.")
    return found


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    asked = {name: [entry["request"] for entry in evidence[name]] for name in PLAN}
    if evidence["kind"] != "recorded_local_execution" or canonical(asked) != canonical(PLAN):
        raise ValueError("Incomplete metrics evidence")
    fields = {"request", "attempt", "datasets"}
    if (evidence.keys() - {"generated_utc"} != {"kind", "host", "pool", "digest", *PLAN} or evidence["host"].keys() != {"code"}
            or any(run.keys() != (fields | {"said", "before", "after"} if name == "blocked" else fields) for name in PLAN for run in evidence[name])):
        raise ValueError("The metrics evidence has other fields than a recording has")
    if evidence != sealed(evidence):
        raise ValueError("Somebody edited the recorded metrics evidence")
    if evidence["host"]["code"] != HOST_DIGEST:
        raise ValueError(f"Older checks judged the metrics evidence. Record it again: {RECORD}")
    recorded, evidence = evidence, unpack(evidence)
    if canonical(sealed(pack(evidence))) != canonical(recorded):
        raise ValueError("The metrics evidence holds rows that no run refers to, or refers to them in another way")
    data, code = source_digests(project_files())
    run_ids, projects, places, spans = set(), set(), set(), []
    try:
        now = moment(evidence.get("generated_utc"))
    except ValueError:
        raise ValueError("The metrics evidence does not say when it was recorded") from None
    for name in PLAN:
        for run in evidence[name]:
            performed = [(run["attempt"], run["request"], "succeeded")] if name != "blocked" else [
                (run["attempt"], run["request"], "failed"), (run["before"], GATE, "succeeded")]
            for attempt, request, status in performed:
                if attempt.keys() != {"manifest", "reason", "cleanup"}:
                    raise ValueError(f"A recorded metrics run has other fields than a run has: {request}")
                manifest = validate(attempt["manifest"])
                if (manifest["code"]["runner_digest"] != runs.RUNNER_DIGEST or manifest["code"]["digest"] != code
                        or installed_packages(manifest) != locked_packages()
                        or name != "histories" and manifest["input"]["files"] != data):
                    raise ValueError(f"Metrics evidence describes older code, input or packages. Record it again: {RECORD}")
                if canonical(attempt["cleanup"]) != canonical(TIDY):
                    raise ValueError("A recorded metrics run was not cleaned up")
                settings = settings_of(request)
                if (canonical([manifest["seed"], manifest["parameters"]]) != canonical([settings.pop("seed"), settings])
                        or manifest["status"] != status or (attempt["reason"] is None) != (status == "succeeded")):
                    raise ValueError(f"A manifest does not belong to its request: {request}")
                created, started, finished = (moment(manifest["timestamps"][name]) for name in ("created", "started", "finished"))
                named = moment(manifest["run_id"].split("-")[1], "%Y%m%dT%H%M%S%fZ")  # The ID carries the time as well.
                if not named <= created <= named + timedelta(seconds=5) or not created <= started <= finished:
                    raise ValueError(f"The times of a recorded run do not fit together: {request}")
                spans.append((created, finished))
                run_ids.add(manifest["run_id"])
                projects.add(manifest["project_id"])
                places.add(canonical([manifest["code"], manifest["dependencies"], manifest["limits"]]))
            # The last one of these runs has published the rows, one file for each dataset.
            files = {f"{dataset}/part-00000.jsonl": {"rows": len(rows), "sha256": digest(feed_file(rows))}
                     for dataset, rows in run["datasets"].items()}
            if manifest["output"] != {"digest": rows_digest(run["datasets"]), "files": files}:
                raise ValueError(f"Recorded rows were changed: {run['request']}")
    busy = min(spans)[0]
    for created, finished in [*sorted(spans), (now, now)]:  # The runs of one recording follow each other without a pause.
        if created > busy + timedelta(minutes=1) or finished > now:
            raise ValueError("The recorded metrics runs do not come from one recording")
        busy = max(busy, finished)
    if now > datetime.now(UTC).replace(tzinfo=None):
        raise ValueError("The metrics evidence comes from the future")
    if len(run_ids) != CONTAINERS or projects != {f"metrics-{number}" for number in range(sum(map(len, PLAN.values())))}:
        raise ValueError("One recorded run stands for several requests")
    image = re.escape(container.RUNTIMES["dbt"].image) + "@sha256:[0-9a-f]{64}"
    if len(places) != 1 or not re.fullmatch(image, manifest["dependencies"]["image"]) or manifest["limits"] != LIMITS:
        raise ValueError("The recorded metrics runs did not share one commit, one computer, the image of dbt and its limits")
    if manifest["code"]["revision"] is None:
        raise ValueError("The recorded metrics runs do not name their commit")
    for run in evidence["blocked"]:
        first, second = (run[name]["manifest"] for name in ("before", "attempt"))
        if first["project_id"] != second["project_id"] or first["timestamps"]["finished"] > second["timestamps"]["created"]:
            raise ValueError(f"The stopped run did not follow the right report of its project: {run['request']}")
    for name, problems in assess(evidence).items():
        if problems:
            raise ValueError(f"Metrics evidence fails {name}: {problems[0]}")
    return recorded


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started = time.monotonic()
    if runs.identity()["revision"] is None:
        sys.exit("Run the check in a clone of the repository. Its evidence names the commit.")
    try:
        with tempfile.TemporaryDirectory(prefix="studio-metrics-") as root:
            container.pin(container.RUNTIMES["dbt"])
            evidence = record(root)
        problems = assess(unpack(evidence))
        if not any(problems.values()):
            validate_evidence(evidence)
    except (RuntimeError, ValueError) as error:
        sys.exit(f"The check could not finish. {error}")
    except (LookupError, TypeError, ArithmeticError) as error:
        sys.exit(f"The check could not finish, because a run published something else. {type(error).__name__}: {error}")
    for name, found in problems.items():
        print(f"{'FAIL' if found else 'PASS'}  {name}", flush=True)
        for problem in found[:3]:
            print(f"      {problem}", file=sys.stderr, flush=True)
    if any(problems.values()):
        sys.exit(1)
    print(f"Verified {CONTAINERS} recorded runs in {time.monotonic() - started:.1f} s.")
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(evidence, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
