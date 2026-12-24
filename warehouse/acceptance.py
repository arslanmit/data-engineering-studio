"""Reproduce the S3 acceptance check with real containers and write its evidence.

Run from the repository root:
    python -m warehouse.acceptance --output warehouse-evidence.json

The checks read recorded runs, so the site build and the tests repeat them on the published evidence. They do not ask
dbt whether a warehouse is right. Other witnesses are the ingestion stage with its own SQL, a calculation in plain
Python, the supervisor that offers the raw rows, kills builds and reads the tables, and the rows that nobody may touch.
"""

import argparse
import functools
import itertools
import json
import queue
import re
import secrets
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from hashlib import sha256
from pathlib import Path

import duckdb

from ingestion import acceptance as ingestion
from ingestion.reconcile import deliveries
from warehouse import lab
from warehouse.lab import CHOICES, LIMITS, MOVES, PAGES, SURPRISES, TABLES, raw_rows, read_lines, states
from warehouse.larger_feed import larger_history, larger_input, with_news
from warehouse.reconcile import audit, differences, expected, failing_tests, judge, lines, resolve, state_digest
from workspace_runner import container, runs
from workspace_runner.acceptance import RESTRICTED, TIDY, brief, finds, limited, prepare_probe, require
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import canonical, digest, files_digest, rows_digest, utc_now, validate
from workspace_runner.store import Workspace, source_digests

RECORD = "python -m warehouse.acceptance --output docs/evidence/warehouse.json"
# From the build plan and from paper, not from any program. Four awards count, and player 7 has moved twice.
TEAM_POINTS = {("2026-01-04", "Owl"): 4, ("2026-01-05", "Elk"): 8, ("2026-01-05", "Owl"): 14}
# The builds of the story: the database, the first and the last load, and whether dbt gets --full-refresh.
BUILDS = [("backfill", 1, 4, False), ("backfill", 8, 8, False), ("backfill", 4, 7, False), ("refresh", 1, 8, False)]
SAFE = {"awards": "replace_players", "versions": "rebuild"}
# The predictions below rest on these settings. A new default in parameters.json must not change them.
SETTINGS = {"seed": 42, "mode": "story", **dict.fromkeys(SURPRISES, True), **SAFE, "decoys": False,
            "stop_on_failed_test": False, "first_kill": 1, "last_kill": 1}
TESTS = 15  # of the dbt project, in schema.yml and tests/. No recorded design can show that a removed one is missing.
KILLS = 22  # in one run. The last of three runs must reach the end of the build, also with a few more models.
PLAN = {
    "designs": [{"mode": "every_surprise", "awards": awards, "versions": versions}
                for awards in CHOICES["awards"] for versions in CHOICES["versions"]],
    "kills": [{"mode": "crash_map", "first_kill": first, "last_kill": first + KILLS - 1}
              for first in range(1, 3 * KILLS, KILLS)],
    "histories": [{"seed": seed, "decoys": True} for seed in range(1, 4)],
    "repeats": [{"seed": 7}],
    "blocked": [{"awards": "merge", "stop_on_failed_test": True}],
    "isolation": [{}],
    "ingestion": [{}],
}
PARALLEL = 3
EMPTY, OFFERED = {name: [] for name in TABLES}, ("pages", "moves")
CASES = [dict(zip(SURPRISES, values)) for values in itertools.product((True, False), repeat=len(SURPRISES))]
LOCK = Path(container.__file__).with_name("images") / "dbt" / "requirements.txt"
ROOT = Path(__file__).parents[1]
# What no manifest of this stage names: the checks, the ingestion stage that they ask, and the recipe of the image.
HOST_DIGEST = files_digest({
    **{path.relative_to(ROOT).as_posix(): digest(path.read_bytes()) for pattern in (
        "warehouse/[!.]*.py", "ingestion/[!.]*.py", "workspace_runner/images/dbt/[!.]*") for path in ROOT.glob(pattern)},
    **{f"ingestion/project/{name}": digest(body) for name, body in ingestion.project_files().items()}})
project_files = functools.cache(lab.project_files)  # The checks ask for it hundreds of times. Nobody may change it.


# Recording

def settings_of(request):
    return {**json.loads(project_files()["parameters.json"]), **SETTINGS, **request}


def perform(project, request, runner):
    project.write("parameters.json", parameters_file(**settings_of(request)))
    attempt = runs.execute(project, runner=runner)
    return attempt, {"request": request, "attempt": brief(attempt)}


def record_run(create, request, runner, files):
    """Run one request that must succeed. Return its record, its builds, the tables after each of them, and all datasets."""
    project = create(files, LIMITS)
    attempt, record = perform(project, request, runner)
    if installed_packages(require(attempt)["manifest"]) != locked_packages():
        raise RuntimeError(f"The image holds other packages than {LOCK.name}. "
                           f"Build it again with: {container.RUNTIMES['dbt'].build}")
    datasets = project.snapshot()[2]
    return record, datasets["builds"], list(states(datasets).values()), datasets


def told(request):
    """List the combinations of surprises in a run, with the place of their last two builds.

    The two builds before the backfill are the same for all of them.
    """
    settings = settings_of(request)
    combinations = CASES if settings["mode"] == "every_surprise" else [{name: settings[name] for name in SURPRISES}]
    return [(surprises, slice(2 + 2 * case, 4 + 2 * case)) for case, surprises in enumerate(combinations)]


def record_design(create, request, runner, files):
    record, builds, tables, _ = record_run(create, request, runner, files)
    if len(builds) != 2 + 2 * len(told(request)):
        raise RuntimeError(f"{named(request)}: the run performed other builds: {performed(builds)}.")
    verdicts = [judge(*tables[steps], *raw_rows(project_files(), surprises)) for surprises, steps in told(request)]
    return {**record, "builds": builds, "tables": tables, "verdicts": verdicts}


def content(state):
    """Identify what a database holds in the same way as the supervisor."""
    return mark("\n".join(sorted(json.dumps([name, row], sort_keys=True) for name in TABLES for row in state[name])))


def record_kills(create, request, runner, files):
    """Say for each table whether a killed build left its old rows or the rows that the finished build ends with.

    A view can also show new versions beside old awards. A stored table that holds anything else is half written.
    """
    record, builds, tables, _ = record_run(create, request, runner, files)
    before, kills = tables[1], []
    for step in range(2, len(builds), 2):
        found, end = tables[step], tables[step + 1]
        kills.append({
            **{name: builds[step][name] for name in ("kill", "exit_status", "killed_before")},
            "tables": {name: "old" if name not in differences(found, before) else "new" if name not in differences(found, end)
                       else "between" if name in builds[step]["views"] else "mixed" for name in TABLES},
            "continued": [builds[step]["found"], builds[step + 1]["found"]] == [content(before), content(found)],
            "repeated": state_digest(resolve(end)), "exit_status_repeated": builds[step + 1]["exit_status"]})
    return {**record, "kills": kills}


def performed(builds):
    return [(build["database"], build["first_load"], build["last_load"], build["full_refresh"]) for build in builds]


def disturbed(before, after, busy):
    """Name the tables in which a build has changed a row of somebody else, even if only its build number."""
    def others(state, name):
        return lines(row for row in state[name] if row["player"] not in busy)

    return [name for name in ("dim_player", "fct_award") if others(before, name) != others(after, name)]


def unsigned(before, after, number):
    """Name the tables with a new or changed row that does not carry the number of the build that wrote it."""
    def content(row):
        return canonical({name: value for name, value in row.items() if name != "build"})

    earlier = {name: set(map(content, before[name])) for name in ("dim_player", "fct_award")}
    return [name for name, known in earlier.items() if any(
        row["build"] != number and content(row) not in known for row in after[name])]


def mark(text):
    """Shorten a text in the same way as the supervisor."""
    return sha256(text.encode()).hexdigest()[:12]


def marks(pages, moves):
    """List each raw row with its load, as the supervisor does."""
    return {"pages": [[page["load"], mark(page["body"])] for page in pages],
            "moves": [[move["load"], mark(f"{move['move_id']} {move['player']} {move['team']}")] for move in moves]}


def record_history(create, request, runner, files):
    """Compare every state of a wild history with the right tables for the loads that the database has read by then."""
    pages, moves = larger_input(request["seed"])
    larger = {name: ingestion.feed_file(rows) for name, rows in {
        PAGES: pages, MOVES: moves, "input/builds.jsonl": larger_history(request["seed"], len(pages))}.items()}
    record, builds, tables, datasets = record_run(create, request, runner, {**files, **larger})
    real, facts, read = marks(pages, moves), [], set()
    for step, build in enumerate(builds):
        before = tables[step - 1] if step and build["database"] == builds[step - 1]["database"] else EMPTY
        fresh = set(range(build["first_load"], build["last_load"] + 1))
        read = fresh if before is EMPTY or build["full_refresh"] else read | fresh
        seen = [[row for row in rows if row["load"] in read] for rows in (pages, moves)]
        busy = with_news(*seen, fresh)
        fact = {name: build[name] for name in ("database", "first_load", "last_load", "full_refresh", "exit_status",
                                               "killed_before", "tests", "failed_tests")}
        fact.update(
            continued=build["found"] == content(before),
            # In place of every row of another load lay a decoy.
            offered=all(sorted(row for row in build[name] if row[0] in fresh) == sorted(row for row in sent if row[0] in fresh)
                        and len(build[name]) == len(sent) and not any(row in sent for row in build[name] if row[0] not in fresh)
                        for name, sent in real.items()),
            disturbed=[] if build["full_refresh"] else disturbed(before, tables[step], busy),
            unsigned=unsigned(before, tables[step], build["build"]),
            quiet_rows=0 if build["full_refresh"] else sum(
                row["player"] not in busy for name in ("dim_player", "fct_award") for row in tables[step][name]))
        if build["exit_status"]:
            # The next build repeats this one. Each table holds its old rows or already those of the repeated build.
            after = tables[step + 1]
            fact["mixed"] = [name for name in differences(tables[step], before, ("build", "player_key"))
                             if name in differences(tables[step], after, ("build", "player_key")) and name not in build["views"]]
        else:
            fact.update(digest=state_digest(resolve(tables[step])), audit=audit(tables[step], *seen))
        facts.append(fact)
    published = {name: datasets.get(name, []) for name in TABLES}
    return {**record, "same_keys": differences(tables[-2], tables[-1], ("build",)), "builds": facts,
            "published": differences(published, tables[-2])}


def record_repeat(create, request, runner, files):
    record, builds, tables, _ = record_run(create, request, runner, files)
    return {**record, "builds": builds, "digests": list(map(state_digest, tables))}


def record_blocked(create, request, runner, files):
    """Publish a complete warehouse. Then let the tests of a wrong one stop the next run."""
    project = create(files, LIMITS)
    before = require(perform(project, SAFE, runner)[0])
    attempt, record = perform(project, request, runner)
    errors = [line for line in attempt["log"].splitlines() if line.startswith("RuntimeError: ")]
    return {**record, "errors": errors, "before": before["manifest"]["run_id"], "after": project.current()}


def record_isolation(create, request, runner, files):
    """Put the probe of the first stage into a dbt project, where it searches for the data of a neighbour."""
    markers = [f"canary-{secrets.token_hex(16)}" for _ in range(2)]
    neighbour = create({"main.py": b"", "input/canary.txt": markers[1].encode()}, LIMITS)
    project = create({name: files[name] for name in ("dbt_project.yml", "main.py")}, LIMITS)
    project.write("input/canary.txt", markers[0].encode())
    attempt = require(runs.execute(
        prepare_probe(project, neighbour.path / "source" / "input" / "canary.txt"), runner=runner))
    seen = project.snapshot()[2]["probe"][0]
    return {"request": request, "attempt": brief(attempt), "own_marker_found": finds(seen, markers[0]),
            "other_marker_found": finds(seen, markers[1]), "limited": limited(seen, LIMITS),
            "seen": {name: seen[name] for name in RESTRICTED}}


def record_ingestion(create, request, runner, files):
    """Send the same deliveries through the ingestion stage. It must publish the pages that this stage reads."""
    feed = deliveries(read_lines(files[PAGES]))
    project = create({**ingestion.project_files(), ingestion.FEED: ingestion.feed_file(feed)}, None)
    project.write("parameters.json", parameters_file(**ingestion.settings_of({**ingestion.CALM, "page_size": 1})))
    attempt = require(runs.execute(project, runner=runner))
    datasets = project.snapshot()[2]
    return {"request": request, "attempt": brief(attempt), "datasets": {
        name: datasets.get(name, []) for name in ("awards", "quarantine", "player_totals")}}


RECORDERS = {"designs": record_design, "kills": record_kills, "histories": record_history, "repeats": record_repeat,
             "blocked": record_blocked, "isolation": record_isolation, "ingestion": record_ingestion}


def record(root, runner=None, plan=PLAN, files=None):
    """Perform a plan. Requests that run at the same time never share a workspace."""
    lanes, numbers, files = queue.SimpleQueue(), itertools.count(), files or project_files()
    for lane in range(PARALLEL):
        lanes.put(Path(root) / f"lane-{lane}")

    def task(name, request):
        lane = lanes.get()
        try:
            def create(files, limits):
                return Workspace(lane).create(f"warehouse-{next(numbers)}", files, limits)

            return RECORDERS[name](create, request, runner, files)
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
    return sealed(pack({"kind": "recorded_local_execution", "generated_utc": utc_now(),
                        "host": {"code": HOST_DIGEST, "duckdb": duckdb.__version__}, **parts}))


def pack(evidence):
    """Store each table once and refer to it by its number, because most builds leave most tables as they are."""
    pool = {}

    def share(rows):
        return pool.setdefault(canonical(rows), len(pool))

    designs = [{**design, "tables": [{name: share(rows) for name, rows in state.items()} for state in design["tables"]]}
               for design in evidence["designs"]]
    return {**evidence, "designs": designs, "tables": list(map(json.loads, pool))}


def unpack(evidence):
    designs = [{**design, "tables": [{name: evidence["tables"][number] for name, number in state.items()}
                                     for state in design["tables"]]} for design in evidence["designs"]]
    return {name: value for name, value in {**evidence, "designs": designs}.items() if name != "tables"}


def sealed(evidence):
    """Add a digest, because the shortened records no longer fit the output digest of their manifest.

    It reveals an edit by hand or a bad merge. It is no signature, so it cannot stop somebody who computes it again.
    """
    content = {name: value for name, value in evidence.items() if name != "digest"}
    return {**content, "digest": digest(canonical(content).encode("ascii"))}


# Checks. Each one yields a sentence for every problem that it finds. They judge what is there, and
# validate_evidence() makes sure that nothing is missing.

def named(request):
    return ", ".join(f"{name}={value}" for name, value in request.items() if name != "mode")


def cases(evidence, **wanted):
    """Yield every recorded choice: its settings, the two builds behind it, their tables and the verdict."""
    for design in evidence["designs"]:
        for (surprises, steps), verdict in zip(told(design["request"]), design["verdicts"], strict=True):
            settings = {**design["request"], **surprises}
            if wanted.items() <= settings.items():
                yield settings, design["builds"][steps], design["tables"][steps], verdict


def full_refresh_and_backfill_agree(evidence):
    """The gate of this stage, for the safe design with every combination of surprises."""
    files = project_files()
    for design in evidence["designs"]:
        for _, steps in told(design["request"]):
            builds = design["builds"][:2] + design["builds"][steps]
            if performed(builds) != BUILDS or any(build["exit_status"] for build in builds):
                yield f"{named(design['request'])}: the run performed other builds: {performed(builds)}."
            first, second = design["tables"][:2]
            if [build["found"] for build in builds] != list(map(content, (EMPTY, first, second, EMPTY))):
                yield f"{named(design['request'])}: a build did not go on where the one before it had ended."
        if SAFE.items() <= design["request"].items():
            # The two builds before the backfill have read less, so other tables are right for them.
            for number, loads in enumerate(((1, 2, 3, 4), (1, 2, 3, 4, 8)), 1):
                seen = ([row for row in rows if row["load"] in loads] for rows in raw_rows(files, dict.fromkeys(SURPRISES, True)))
                if wrong := differences(resolve(design["tables"][number - 1]), expected(*seen)):
                    yield f"{named(design['request'])}: build {number} is wrong in {wrong}."
    for settings, _, tables, verdict in cases(evidence, **SAFE):
        if verdict["differ"] or differences(*tables, without=("build",)):
            yield f"{named(settings)}: the backfill and the full refresh differ in {verdict['differ']}."
        right = expected(*raw_rows(files, settings))
        for name, state in zip(("backfill", "refresh"), tables):
            if wrong := differences(resolve(state), right):
                yield f"{named(settings)}: the {name} is wrong in {wrong}."
            if all(settings[name] for name in SURPRISES) and TEAM_POINTS != {
                    (row["date_key"], row["team"]): row["points"] for row in state["team_points"]}:
                yield f"{name}: the teams have other points than on paper."


def audited(evidence, question):
    """Ask one question about every finished state of the safe design, also about those of the larger feeds."""
    for settings, _, _, verdict in cases(evidence, **SAFE):
        for name in ("backfill", "refresh"):
            if verdict[name][question]:
                yield f"{named(settings)}: {verdict[name][question]} in the {name}."
    for history in evidence["histories"]:
        for number, build in enumerate(history["builds"], 1):
            if not build["exit_status"] and (found := build.get("audit", {question: ["nobody has asked"]})[question]):
                yield f"Seed {history['request']['seed']}, build {number}: {found[:5]}."


def versions_follow_each_other(evidence):
    yield from audited(evidence, "versions")


def awards_have_valid_keys(evidence):
    yield from audited(evidence, "keys")


def totals_match_the_ingestion(evidence):
    yield from audited(evidence, "totals")
    for stage in evidence["ingestion"]:
        published = stage["datasets"]
        for settings, _, tables, _ in cases(evidence, **SAFE, **dict.fromkeys(SURPRISES, True)):
            for state in tables:
                stored = Counter()
                for row in state["fct_award"]:
                    stored[row["player"], row["points"], row["event_id"]] += 1
                if (stored != Counter((row["player"], row["points"], row["event_id"]) for row in published["awards"])
                        or lines(state["quarantine"]) != lines(published["quarantine"])):
                    yield f"{named(settings)}: the warehouse holds other awards than the ingestion stage has published."


def input_comes_from_the_ingestion(evidence):
    """The digest of the file that the ingestion stage has published is the digest of the file that this stage reads."""
    for stage in evidence["ingestion"]:
        published = stage["attempt"]["manifest"]["output"]["files"]["raw_pages/part-00000.jsonl"]["sha256"]
        for name in ("designs", "kills", "repeats"):
            for entry in evidence[name]:
                if entry["attempt"]["manifest"]["input"]["files"][PAGES] != published:
                    yield f"{name}, {named(entry['request'])}: the pages come from somewhere else."


def predicted(settings):
    """Work out on paper which award ends in which team, after the backfill and after the full refresh.

    No program under test takes part.
    """
    late_award, contradiction, late_move = (settings[name] for name in SURPRISES)
    design, versions = settings["awards"], settings["versions"]
    accepted = "AB" + "C" * (not contradiction) + "D" * late_award + "E"

    def teams(event, moved, broken=False):
        """List the versions that an award finds. Player 7 leaves Fox for Elk at 9:00, and Elk for Owl at 10:01."""
        if broken and event in "AB":
            return {"A": ["Fox", "Elk"], "B": ["Elk"]}[event]  # The new version stays open from 9:00 on.
        first = "Elk" if moved else "Fox"
        return [first if event == "A" else "Owl", *([first] if event == "B" and versions == "end_included" else [])]

    refresh = [(event, team) for event in accepted for team in teams(event, late_move)]
    stored = [(event, team) for event in "ABCE" for team in teams(event, False)]  # what the first two builds have left
    delivered = [event for event in "C" + "D" * late_award if event in accepted]
    broken = late_move and versions == "close_current"
    fresh = [(event, team) for event in delivered for team in teams(event, late_move, broken)]
    if design == "replace_players":
        news = "CD" + "AB" * late_move
        stored = [(event, team) for event, team in stored if event not in news] + [
            (event, team) for event in accepted if event in news for team in teams(event, late_move, broken)]
    elif design == "merge":
        stored = [(event, team) for event, team in stored if event not in delivered] + fresh
    elif design == "append":
        stored += fresh  # The awards of a page that is read twice are there twice.
    return sorted(stored), sorted(refresh)


def every_design_ends_as_predicted(evidence):
    """Unsafe designs must fail in exactly the way that theory says. Otherwise nobody could trust the comparison."""
    files = project_files()
    for settings, _, tables, verdict in cases(evidence):
        right = predicted({**settings, **SAFE})[1]
        for name, state, awards in zip(("backfill", "refresh"), tables, predicted(settings)):
            teams = {version["player_key"]: version["team"] for version in state["dim_player"]}
            found = sorted((str(row["event_id"]), str(teams.get(row["player_key"]))) for row in state["fct_award"])
            if found != awards:
                yield f"{named(settings)}: the {name} ends with {found} instead of {awards}."
            broken = name == "backfill" and settings["versions"] == "close_current" and settings["late_move"]
            if audit(state, *raw_rows(files, settings))["versions"] != ([7] if broken else []):
                yield f"{named(settings)}: the versions after the {name} are not as predicted."
            if bool(verdict[name]["wrong"]) != (broken or awards != right):
                yield f"{named(settings)}: the {name} is wrong in {verdict[name]['wrong']}, which nobody has predicted."


def every_wrong_warehouse_is_noticed(evidence):
    """The questions of this stage must notice each wrong result, and no right one. So must the tests of the project."""
    for settings, builds, tables, verdict in cases(evidence):
        raw = raw_rows(project_files(), settings)
        for name, build, state in zip(("backfill", "refresh"), builds, tables):
            wrong, found = verdict[name]["wrong"], verdict[name]
            if bool(wrong) != any(found[question] for question in ("versions", "keys", "totals")):
                yield f"{named(settings)}: the {name} is wrong in {wrong}, but the questions find {found}."
            if build["failed_tests"] != (must_fail := failing_tests(state, *raw)) or bool(wrong) != bool(must_fail):
                yield f"{named(settings)}: dbt fails {build['failed_tests']} after the {name} instead of {must_fail}."
            if build["tests"] < TESTS:
                yield f"{named(settings)}: dbt ran only {build['tests']} of {TESTS} tests after the {name}."
        if verdict["differ"] and not verdict["backfill"]["wrong"]:
            yield f"{named(settings)}: the builds differ although the backfill is right."
    agreeing = [verdict for _, _, _, verdict in cases(evidence) if verdict["backfill"]["wrong"] and not verdict["differ"]]
    if evidence["designs"] and len(evidence["designs"]) == len(PLAN["designs"]) and not agreeing:
        yield "No recorded design is wrong in both builds, so nothing shows that their agreement is not enough."


def larger_feeds_agree_after_every_build(evidence):
    for history in evidence["histories"]:
        seed, read = history["request"]["seed"], set()
        pages, moves = larger_input(seed)
        planned = larger_history(seed, len(pages))
        if history["attempt"]["manifest"]["input"]["files"] != {
                name: digest(ingestion.feed_file(rows)) for name, rows in {
                    PAGES: pages, MOVES: moves, "input/builds.jsonl": planned}.items()}:
            yield f"Seed {seed}: the run read another input."
        if performed(history["builds"]) != performed([{"full_refresh": False, **build} for build in planned]):
            yield f"Seed {seed}: the run performed other builds."
            continue
        for number, (build, plan) in enumerate(zip(history["builds"], planned), 1):
            fresh = set(range(plan["first_load"], plan["last_load"] + 1))
            read = fresh if plan["database"] == "refresh" or plan.get("full_refresh") else read | fresh
            if not build["continued"]:
                yield f"Seed {seed}, build {number}: it did not go on where the build before it had ended."
            if "stop_before" in plan and build["exit_status"] == -9 and build["killed_before"]:
                if build["mixed"]:
                    yield f"Seed {seed}, build {number}: the kill left {build['mixed']} half written."
                continue
            # A build with fewer changes can end before its kill. Then it must be as good as any other.
            right = expected(*([row for row in rows if row["load"] in read] for rows in (pages, moves)))
            if build["exit_status"] or build.get("digest") != state_digest(right):
                yield f"Seed {seed}, build {number}: another warehouse than the {len(read)} loads give."
            if build["failed_tests"] or build["tests"] < TESTS:
                yield f"Seed {seed}, build {number}: dbt ran {build['tests']} tests, and {build['failed_tests']} failed."
        if not any(build["killed_before"] for build in history["builds"]):
            yield f"Seed {seed}: every build has survived."
        if history["same_keys"]:
            yield f"Seed {seed}: the full refresh changed the keys of {history['same_keys']}."
        if history["published"]:
            yield f"Seed {seed}: the run published other rows of {history['published']} than the last backfill has left."


def builds_touch_only_what_is_new(evidence):
    """An increment may read only its loads, and may write only the rows of players about whom they say something."""
    for design in evidence["designs"]:
        if SAFE.items() <= design["request"].items():
            for surprises, steps in told(design["request"]):
                first, second, backfill, refresh = design["tables"][:2] + design["tables"][steps]
                busy = with_news(*raw_rows(project_files(), surprises), {4, 5, 6, 7})
                if found := disturbed(second, backfill, busy):
                    yield f"{named(surprises)}: the backfill wrote to rows of {found} that it had no news about."
                written = (EMPTY, first), (first, second), (second, backfill), (EMPTY, refresh)
                for number, (before, after) in enumerate(written, 1):
                    if found := unsigned(before, after, number):
                        yield f"{named(surprises)}: build {number} did not sign what it wrote to {found}."
    for history in evidence["histories"]:
        for number, build in enumerate(history["builds"], 1):
            if not build["offered"]:
                yield f"Seed {history['request']['seed']}, build {number}: no decoys lay beside its loads."
            if build["disturbed"] or build["unsigned"]:
                yield (f"Seed {history['request']['seed']}, build {number}: it wrote to other rows of {build['disturbed']}, "
                       f"or did not sign rows of {build['unsigned']}.")
        if sum(build["quiet_rows"] for build in history["builds"]) < 100:
            yield f"Seed {history['request']['seed']}: hardly any row had a reason to stay untouched."


def killed_builds_are_repaired_by_repeating_them(evidence):
    """Kill the backfill before each change that it makes. Its repetition must end like a build that nobody killed."""
    kills = [kill for part in evidence["kills"] for kill in part["kills"]]
    planned = [number for part in evidence["kills"]
               for number in range(part["request"]["first_kill"], part["request"]["last_kill"] + 1)]
    if not planned:
        return
    right = state_digest(expected(*raw_rows(project_files(), dict.fromkeys(SURPRISES, True))))
    died = [kill["exit_status"] == -9 and bool(kill["killed_before"]) for kill in kills]
    if [kill["kill"] for kill in kills] != planned or planned != list(range(1, len(planned) + 1)):
        yield "Some changes were skipped."
    if False not in died or any(died[died.index(False):]) or any(
            kill["exit_status"] for kill, dead in zip(kills, died) if not dead):
        yield "The kills did not reach the last change of the build. A project with more changes needs a larger KILLS."
    followed = {(kill["killed_before"] or "").split(" ")[0] for kill in kills}
    if not {"create", "alter", "delete", "insert", "drop", "COMMIT"} <= followed:
        yield "Some kinds of statements never were the next one."
    for kill in kills:
        if "mixed" in kill["tables"].values():
            yield f"A kill before change {kill['kill']} left a table half written: {kill['tables']}."
        if not kill["continued"]:
            yield f"A kill before change {kill['kill']} was not repeated in the database that it had left."
        if kill["repeated"] != right or kill["exit_status_repeated"]:
            yield f"A kill before change {kill['kill']} was not repaired."
    if not any(kill["tables"]["dim_player"] == "new" and kill["tables"]["fct_award"] == "old" for kill in kills):
        yield "No kill left new versions beside old awards, so nothing was there to repair."


def failed_test_publishes_nothing(evidence):
    for run in evidence["blocked"]:
        if run["attempt"]["reason"] != "The program exited with status 1." or not any(
                re.search(r"Build 3 is not published, because it failed .*awards_match_the_deliveries", error)
                for error in run["errors"]):
            yield f"The run did not stop at its tests: {run['attempt']['reason']} {run['errors']}"
        if run["after"] != run["before"] or run["before"] == run["attempt"]["manifest"]["run_id"]:
            yield "Readers saw another snapshot after the failed run."


def order_of_the_rows_changes_nothing(evidence):
    """The seed decides in which order the raw rows lie in the database. Every build must end with the same rows."""
    for design in evidence["designs"]:
        if SAFE.items() <= design["request"].items():
            told = [state_digest(state) for state in design["tables"][:4]]  # The first case has all surprises.
            for run in evidence["repeats"]:
                if run["digests"] != told:
                    yield f"{named(run['request'])}: another order of the raw rows led to other rows."
                if any(build[name] == other[name] for build, other in zip(run["builds"], design["builds"]) for name in OFFERED):
                    yield f"{named(run['request'])}: the raw rows lay there in the same order."


def dbt_runs_in_isolation(evidence):
    for run in evidence["isolation"]:
        wanted = {**RESTRICTED, "shared_memory": "allowed"}  # its own, which no other container can see
        if run["seen"] != wanted:
            yield f"The probe saw {({name: value for name, value in run['seen'].items() if value != wanted[name]})}."
        if (run["own_marker_found"], run["other_marker_found"], run["limited"]) != (True, False, True):
            yield "The probe found the data of another project, or the limits do not hold."


CHECKS = {
    full_refresh_and_backfill_agree: "The backfill ends with the same rows as a full refresh",
    versions_follow_each_other: "The versions of each player follow each other and the moves, without a gap or an overlap",
    awards_have_valid_keys: "Every award points to the version and the day of its own moment",
    totals_match_the_ingestion: "All points and awards match what the ingestion stage has counted",
    input_comes_from_the_ingestion: "The pages are byte for byte those that the ingestion stage publishes",
    every_design_ends_as_predicted: "All 96 choices end as predicted, also those with a wrong warehouse",
    every_wrong_warehouse_is_noticed: "Every wrong warehouse is noticed, and no right one is blamed",
    larger_feeds_agree_after_every_build: "Larger feeds are right after every build of a wild history",
    builds_touch_only_what_is_new: "A build reads only its loads and writes only players with news",
    killed_builds_are_repaired_by_repeating_them: "A build that dies before any of its changes is repaired by repeating it",
    failed_test_publishes_nothing: "A failed test leaves the last snapshot in place",
    order_of_the_rows_changes_nothing: "The order of the raw rows changes nothing",
    dbt_runs_in_isolation: "dbt runs without network, host files and privileges",
}


def assess(evidence):
    """Return the problems that each check finds."""
    return {check.__name__: list(check(evidence)) for check in CHECKS}


def locked_packages():
    """Read which packages the image must hold. pip comes with the Python image."""
    return dict(re.findall(r"^([a-z0-9-]+)==([^\s;]+)", LOCK.read_text(), re.MULTILINE))


def installed_packages(manifest):
    packages = {re.sub(r"[-_.]+", "-", name).lower(): version
                for name, version in manifest["dependencies"]["packages"].items()}
    packages.pop("pip", None)
    return packages


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    asked = {name: [entry["request"] for entry in evidence[name]] for name in PLAN}
    if evidence["kind"] != "recorded_local_execution" or asked != json.loads(json.dumps(PLAN)):
        raise ValueError("Incomplete warehouse evidence")
    if evidence != sealed(evidence):
        raise ValueError("Somebody edited the recorded warehouse evidence")
    if evidence["host"]["code"] != HOST_DIGEST:
        raise ValueError(f"Older checks judged the warehouse evidence. Record it again: {RECORD}")
    recorded, evidence = evidence, unpack(evidence)
    data, code = source_digests(project_files())
    run_ids = set()
    for name in PLAN:
        for entry in evidence[name]:
            manifest = validate(entry["attempt"]["manifest"])
            dbt = name != "ingestion"
            if (manifest["code"]["runner_digest"] != runs.RUNNER_DIGEST
                    or dbt and installed_packages(manifest) != locked_packages()
                    or name not in ("ingestion", "isolation") and manifest["code"]["digest"] != code
                    or name not in ("ingestion", "isolation", "histories") and manifest["input"]["files"] != data):
                raise ValueError(f"Warehouse evidence describes older code, input or packages. Record it again: {RECORD}")
            if entry["attempt"]["cleanup"] != TIDY:
                raise ValueError("A recorded warehouse run was not cleaned up")
            if (name not in ("ingestion", "isolation")
                    and {"seed": manifest["seed"], **manifest["parameters"]} != settings_of(entry["request"])
                    or manifest["status"] != ("failed" if name == "blocked" else "succeeded")):
                raise ValueError(f"A manifest does not belong to its request: {entry['request']}")
            run_ids.add(manifest["run_id"])
    if len(run_ids) != sum(map(len, PLAN.values())):
        raise ValueError("One recorded run stands for several requests")
    for design in evidence["designs"]:
        if not len(design["builds"]) == len(design["tables"]) == 2 + 2 * len(told(design["request"])):
            raise ValueError("Incomplete warehouse evidence")
        published = {"builds": design["builds"], "states": [
            {"step": step, "table": name, "row": row} for step, state in enumerate(design["tables"], 1)
            for name in TABLES for row in state[name]]}
        verdicts = [judge(*tables, *raw_rows(project_files(), settings))
                    for settings, _, tables, _ in cases({"designs": [design]})]
        if rows_digest(published) != design["attempt"]["manifest"]["output"]["digest"] or verdicts != design["verdicts"]:
            raise ValueError(f"Recorded rows or their verdict were changed: {design['request']}")
    for name, problems in assess(evidence).items():
        if problems:
            raise ValueError(f"Warehouse evidence fails {name}: {problems[0]}")
    return recorded


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started = time.monotonic()
    runs.identity()
    try:
        with tempfile.TemporaryDirectory(prefix="studio-warehouse-") as root:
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
