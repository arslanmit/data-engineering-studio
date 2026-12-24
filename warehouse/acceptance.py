"""Reproduce the S3 acceptance check with real containers and write its evidence.

Run from the repository root:
    python -m warehouse.acceptance --output warehouse-evidence.json

The checks read recorded runs, so the site build and the tests repeat them on the published evidence. They do not ask
dbt whether a warehouse is right. Other witnesses are the ingestion stage with its own SQL, a calculation in plain
Python, the supervisor that offers the raw rows, kills builds and reads the tables, and the rows that nobody may touch.
"""

import argparse
import contextlib
import itertools
import json
import queue
import random
import re
import secrets
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import duckdb

from ingestion import acceptance as ingestion
from ingestion.reconcile import deliveries
from warehouse.lab import CHOICES, LIMITS, MOVES, PAGES, SURPRISES, TABLES, project_files, raw_rows, read_lines, states
from warehouse.reconcile import audit, differences, expected, judge, lines, resolve, state_digest
from workspace_runner import container, runs
from workspace_runner.acceptance import RESTRICTED, TIDY, brief, finds, limited, prepare_probe, require
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import canonical, digest, files_digest, rows_digest, utc_now, validate
from workspace_runner.store import Workspace, source_digests

RECORD = "python -m warehouse.acceptance --output docs/evidence/warehouse.json"
# From the build plan and from paper, not from any program. Four awards count, and player 7 has moved twice.
TEAM_POINTS = {("2026-01-04", "Blue"): 4, ("2026-01-05", "Blue"): 8, ("2026-01-05", "Green"): 8, ("2026-01-05", "Red"): 6}
SAFE = {"awards": "replace_players", "versions": "rebuild"}
# The predictions below rest on these settings. A new default in parameters.json must not change them.
SETTINGS = {"seed": 42, "mode": "story", **dict.fromkeys(SURPRISES, True), **SAFE, "decoys": False,
            "stop_on_failed_test": False, "first_kill": 1, "last_kill": 1}
KILLS = 18  # in one run. The last of three runs must reach the end of the build.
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
CASES = [dict(zip(SURPRISES, values)) for values in itertools.product((True, False), repeat=len(SURPRISES))]
LOCK = Path(container.__file__).with_name("images") / "dbt" / "requirements.txt"
# The checks and the reconciliation run on the host, outside every manifest.
HOST_DIGEST = files_digest({path.name: digest(path.read_bytes()) for path in Path(__file__).parent.glob("[!.]*.py")})


# Recording

def settings_of(request):
    return {**json.loads(project_files()["parameters.json"]), **SETTINGS, **request}


def perform(project, request, runner):
    project.write("parameters.json", parameters_file(**settings_of(request)))
    attempt = runs.execute(project, runner=runner)
    return attempt, {"request": request, "attempt": brief(attempt)}


def record_run(create, request, runner, files=None):
    """Run one request that must succeed. Return its record, its builds and the tables after each of them."""
    project = create({**project_files(), **(files or {})}, LIMITS)
    attempt, record = perform(project, request, runner)
    require(attempt)
    datasets = project.snapshot()[2]
    return record, datasets["builds"], list(states(datasets).values())


def record_design(create, request, runner):
    record, builds, tables = record_run(create, request, runner)
    raw = [raw_rows(project_files(), case) for case in CASES]
    # Two builds come before the backfills. After them, each combination of surprises has a backfill and a refresh.
    verdicts = [judge(*tables[2 + 2 * case:4 + 2 * case], *raw[case]) for case in range(len(CASES))]
    return {**record, "builds": builds, "tables": tables, "verdicts": verdicts}


def record_kills(create, request, runner):
    """Say for each table whether a killed build left its old rows or the rows that the finished build ends with."""
    record, builds, tables = record_run(create, request, runner)
    before, kills = tables[1], []
    for step in range(2, len(builds), 2):
        found, end = tables[step], tables[step + 1]
        kills.append({
            **{name: builds[step][name] for name in ("kill", "exit_status", "killed_before")},
            "tables": {name: "old" if name not in differences(found, before) else
                       "new" if name not in differences(found, end) else "mixed" for name in TABLES},
            "repeated": state_digest(resolve(end)), "exit_status_repeated": builds[step + 1]["exit_status"]})
    return {**record, "kills": kills}


def hour(number, minute=0):
    return f"{datetime(2026, 1, 5, tzinfo=UTC) + timedelta(hours=number, minutes=minute):%Y-%m-%dT%H:%M:%SZ}"


def larger_input(seed, awards=90, size=6):
    """Generate four days of awards and moves. Many share a moment, because both happen at full hours."""
    chance, sent, moves = random.Random(seed), [], []
    contradictions = (lambda row: {"points": row["points"] + 1}, lambda row: {"player": row["player"] % 20 + 1},
                      lambda row: {"event_time": hour(97)}, lambda row: {"source_partition": 9})
    for number in range(awards):
        contradicted = number % 15 == 7
        # Neighbours differ only in the case of a letter. Some players lose their only award to a contradiction.
        row = {"event_id": f"{'Ee'[number % 2]}{number // 2:03}", "points": chance.randint(1, 20),
               "player": 1000 + number if contradicted and number % 2 else chance.randint(1, 20),
               "event_time": hour(max(0, number * 96 // awards - chance.choice((0, 0, 0, 30))), chance.choice((0, 0, 17))),
               "schema_version": 1, "source_partition": chance.randint(0, 3)}
        if number % 50 == 3:
            row.update(player=7, points=2_000_000_000)  # Their sum needs more than 32 bits.
        sent.append((number, row))
        if contradicted:
            sent.append((number + chance.randint(1, 60), {**row, **contradictions[number // 15 % 4](row)}))
        elif chance.random() < 0.2:
            sent.append((number + chance.randint(1, 60), row))
    feed = [{**row, "ingested_at": hour(place)} for place, row in sorted(sent, key=lambda entry: entry[0])]
    pages = []
    for load, start in enumerate(range(0, len(feed), size), 1):
        end = min(start + size, len(feed))
        pages.append({"load": load, "cursor": f"after-{start}" if start else "", "body": canonical({
            "deliveries": feed[start:end], "next_cursor": f"after-{end}", "has_more": end < len(feed)}) + "\n"})
    loads, contradictions = len(pages), (
        lambda move: {"team": "Grey"}, lambda move: {"moved_at": hour(50)}, lambda move: {"player": move["player"] % 20 + 1})
    hours = {row["player"]: number * 96 // awards for number, row in sent if row["event_time"] == hour(number * 96 // awards)}
    for player in filter(lambda player: player % 10, range(1, 24)):  # Every tenth player never moves.
        # Many players move in the very moment of an award.
        moment = hours.get(player, 0) if player % 3 else chance.randint(-48, 40)
        for _ in range(chance.randint(1, 4)):
            number = len({move["move_id"] for move in moves})
            load = min(loads, max(1, moment * loads // 96) + chance.choice((0, 0, 0, chance.randint(1, loads))))
            move = {"load": load, "move_id": f"{'Mm'[number % 2]}{number // 2:03}", "player": player,
                    "team": chance.choice(("Red", "Blue", "Green")), "moved_at": hour(moment), "ingested_at": hour(load)}
            moves.append(move)
            later = {"load": chance.randint(load, loads), "ingested_at": hour(100)}
            if number % 8 == 5:
                moves.append({**move, **later, **contradictions[number // 8 % 3](move)})
            elif chance.random() < 0.2:
                moves.append({**move, **later})
            moment += chance.choice((0, chance.randint(1, 40)))  # Sometimes a player moves twice in one moment.
    return pages, sorted(moves, key=lambda move: move["load"])


def larger_history(seed, loads):
    """Read the loads in a wild order: skip some, come back for them, repeat others, and die now and then."""
    chance, builds, done = random.Random(seed), [], set()

    def build(first, last, **options):
        nonlocal done
        if len(builds) in deaths:
            builds.append({"database": "backfill", "first_load": first, "last_load": last, **options,
                           # The first build has fewer statements, because it finds no table that it could change.
                           "stop_before": chance.randint(25, 45) if builds else chance.randint(10, 30)})
        builds.append({"database": "backfill", "first_load": first, "last_load": last, **options})
        done = set(range(first, last + 1)) | (set() if options else done)

    deaths = {chance.randint(0, 3), chance.randint(5, 8)}
    build(1, chance.randint(2, 4))
    while max(done) < loads:
        first = max(done) + 1 + chance.randint(0, 2)  # Skip up to two loads.
        build(min(first, loads), min(loads, first + chance.randint(0, 4)))
        if chance.random() < 0.4:
            first = chance.choice(sorted(done))
            build(first, min(max(done), first + chance.randint(0, 3)))  # Repeat a range, whatever lies in it.
    build(1, chance.randint(loads // 2, loads - 1), full_refresh=True)
    while missing := sorted(set(range(1, loads + 1)) - done):
        build(max(1, missing[0] - chance.randint(0, 2)), min(loads, missing[0] + chance.randint(0, 4)))
    return [*builds, {"database": "refresh", "first_load": 1, "last_load": loads}]


def with_news(pages, moves, fresh):
    """Name the players about whom the fresh loads say anything. Every variant of an event or move counts."""
    found = set()
    for key, rows in (("event_id", [(page["load"], row) for page in pages for row in deliveries([page])]),
                      ("move_id", [(move["load"], move) for move in moves])):
        touched = {row[key] for load, row in rows if load in fresh}
        found |= {row["player"] for _, row in rows if row[key] in touched}
    return found


def record_history(create, request, runner):
    """Compare every state of a wild history with the right tables for the loads that the database has read by then."""
    pages, moves = larger_input(request["seed"])
    files = {name: ingestion.feed_file(rows) for name, rows in {
        PAGES: pages, MOVES: moves, "input/builds.jsonl": larger_history(request["seed"], len(pages))}.items()}
    record, builds, tables = record_run(create, request, runner, files)
    real = {page["load"]: sha256(page["body"].encode()).hexdigest() for page in pages}
    empty, facts, read = {name: [] for name in TABLES}, [], set()
    for step, build in enumerate(builds):
        before = tables[step - 1] if step and build["database"] == builds[step - 1]["database"] else empty
        fresh = set(range(build["first_load"], build["last_load"] + 1))
        read = fresh if before is empty or build["full_refresh"] else read | fresh
        seen = [[row for row in rows if row["load"] in read] for rows in (pages, moves)]
        busy = with_news(*seen, fresh)

        def quiet(state, name):
            return [] if build["full_refresh"] else lines(row for row in state[name] if row["player"] not in busy)

        fact = {name: build[name] for name in ("database", "first_load", "last_load", "full_refresh", "exit_status")}
        fact.update(killed_before=build["killed_before"], rows={name: len(tables[step][name]) for name in TABLES},
                    # Decoys lie in front of all other loads, and nobody without news may be touched.
                    offered=[load for load, body in build["offered"] if body == real[load]] == sorted(fresh & real.keys()),
                    disturbed=[name for name in ("dim_player", "fct_award")
                               if quiet(tables[step], name) != quiet(before, name)],
                    quiet_rows=sum(len(quiet(tables[step], name)) for name in ("dim_player", "fct_award")))
        if build["exit_status"]:
            # The next build repeats this one. Each table holds its old rows or already those of the repeated build.
            after = tables[step + 1]
            fact["mixed"] = [name for name in differences(tables[step], before, ("build", "player_key"))
                             if name in differences(tables[step], after, ("build", "player_key"))]
        else:
            fact.update(digest=state_digest(resolve(tables[step])), audit=audit(tables[step], seen[0]))
        facts.append(fact)
    return {**record, "same_keys": differences(tables[-2], tables[-1], ("build",)), "builds": facts}


def record_repeat(create, request, runner):
    record, _, tables = record_run(create, request, runner)
    return {**record, "digests": list(map(state_digest, tables))}


def record_blocked(create, request, runner):
    """Publish a complete warehouse. Then let the tests of a wrong one stop the next run."""
    project = create(project_files(), LIMITS)
    before = require(perform(project, SAFE, runner)[0])
    attempt, record = perform(project, request, runner)
    errors = [line for line in attempt["log"].splitlines() if line.startswith("RuntimeError: ")]
    return {**record, "errors": errors, "before": before["manifest"]["run_id"], "after": project.current()}


def record_isolation(create, request, runner):
    """Put the probe of the first stage into a dbt project, where it searches for the data of a neighbour."""
    markers = [f"canary-{secrets.token_hex(16)}" for _ in range(2)]
    neighbour = create({"main.py": b"", "input/canary.txt": markers[1].encode()}, LIMITS)
    project = create({name: project_files()[name] for name in ("dbt_project.yml", "main.py")}, LIMITS)
    project.write("input/canary.txt", markers[0].encode())
    attempt = require(runs.execute(
        prepare_probe(project, neighbour.path / "source" / "input" / "canary.txt"), runner=runner))
    seen = project.snapshot()[2]["probe"][0]
    return {"request": request, "attempt": brief(attempt), "own_marker_found": finds(seen, markers[0]),
            "other_marker_found": finds(seen, markers[1]), "limited": limited(seen, LIMITS),
            "seen": {name: seen[name] for name in RESTRICTED}}


def record_ingestion(create, request, runner):
    """Send the same deliveries through the ingestion stage. It must publish the pages that this stage reads."""
    feed = deliveries(read_lines(project_files()[PAGES]))
    project = create({**ingestion.project_files(), ingestion.FEED: ingestion.feed_file(feed)}, None)
    project.write("parameters.json", parameters_file(**ingestion.settings_of({**ingestion.CALM, "page_size": 1})))
    attempt = require(runs.execute(project, runner=runner))
    datasets = project.snapshot()[2]
    return {"request": request, "attempt": brief(attempt), "datasets": {
        name: datasets.get(name, []) for name in ("awards", "quarantine", "player_totals")}}


RECORDERS = {"designs": record_design, "kills": record_kills, "histories": record_history, "repeats": record_repeat,
             "blocked": record_blocked, "isolation": record_isolation, "ingestion": record_ingestion}


def record(root, runner=None, plan=PLAN):
    """Perform a plan. Requests that run at the same time never share a workspace."""
    lanes, numbers = queue.SimpleQueue(), itertools.count()
    for lane in range(PARALLEL):
        lanes.put(Path(root) / f"lane-{lane}")

    def task(name, request):
        lane = lanes.get()
        try:
            def create(files, limits):
                return Workspace(lane).create(f"warehouse-{next(numbers)}", files, limits)

            return RECORDERS[name](create, request, runner)
        finally:
            lanes.put(lane)

    with ThreadPoolExecutor(PARALLEL) as pool:
        started = {name: [pool.submit(task, name, request) for request in plan.get(name, [])] for name in PLAN}
        parts = {name: [future.result() for future in futures] for name, futures in started.items()}
    return sealed({"kind": "recorded_local_execution", "generated_utc": utc_now(),
                   "host": {"code": HOST_DIGEST, "duckdb": duckdb.__version__}, **parts})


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
        for case, surprises in enumerate(CASES):
            settings, steps = {**design["request"], **surprises}, slice(2 + 2 * case, 4 + 2 * case)
            if wanted.items() <= settings.items():
                yield settings, design["builds"][steps], design["tables"][steps], design["verdicts"][case]


def full_refresh_and_backfill_agree(evidence):
    """The gate of this stage, for the safe design with every combination of surprises."""
    files = project_files()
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
            if "audit" in build and build["audit"][question]:
                yield f"Seed {history['request']['seed']}, build {number}: {build['audit'][question][:5]}."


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

    No program under test takes part. A question mark stands where a merge meets two versions of one award, because
    then nobody can say which one wins.
    """
    late_award, contradiction, late_move = (settings[name] for name in SURPRISES)
    design, versions = settings["awards"], settings["versions"]
    accepted = "AB" + "C" * (not contradiction) + "D" * late_award + "E"

    def teams(event, moved, broken=False):
        """List the versions that an award finds. Player 7 is in Green from 9:00 and in Blue from 10:01."""
        if broken and event in "AB":
            return {"A": ["Red", "Green"], "B": ["Green"]}[event]  # The new version stays open from 9:00 on.
        first = "Green" if moved else "Red"
        right = {"A": first, "B": "Blue", "C": "Blue", "D": "Blue", "E": "Red"}[event]
        return [right, *([first] if event == "B" and versions == "end_included" else [])]

    refresh = [(event, team) for event in accepted for team in teams(event, late_move)]
    stored = [(event, team) for event in "ABCE" for team in teams(event, False)]  # what the first two builds have left
    delivered = [event for event in "C" + "D" * late_award + "B" * late_move if event in accepted]
    broken = late_move and versions == "close_current"
    fresh = [(event, team) for event in delivered for team in teams(event, late_move, broken)]
    if design == "replace_players":
        news = "CD" + "AB" * late_move
        stored = [(event, team) for event, team in stored if event not in news] + [
            (event, team) for event in accepted if event in news for team in teams(event, late_move, broken)]
    elif design == "merge":
        stored = [(event, team) for event, team in stored if event not in delivered] + fresh
        if late_move and versions == "end_included":
            stored = [(event, "?" if event == "B" else team) for event, team in stored]
    elif design == "append":
        stored += fresh  # The awards of a page that is read twice are there twice.
    return sorted(stored), sorted(refresh)


def every_design_ends_as_predicted(evidence):
    """Unsafe designs must fail in exactly the way that theory says. Otherwise nobody could trust the comparison."""
    for settings, builds, tables, _ in cases(evidence):
        if any(build["exit_status"] for build in builds):
            yield f"{named(settings)}: dbt did not finish."
        for name, state, awards in zip(("backfill", "refresh"), tables, predicted(settings)):
            unknown = {event for event, team in awards if team == "?"}
            found = sorted((row["event_id"], "?" if row["event_id"] in unknown else row["team"])
                           for row in resolve_loosely(state))
            if found != awards:
                yield f"{named(settings)}: the {name} ends with {found} instead of {awards}."
            broken = name == "backfill" and settings["versions"] == "close_current" and settings["late_move"]
            if audit(state, [])["versions"] != ([7] if broken else []):
                yield f"{named(settings)}: the versions after the {name} are not as predicted."


def resolve_loosely(state):
    """Name the team behind each key, also for versions that overlap."""
    teams = {version["player_key"]: version["team"] for version in state["dim_player"]}
    return [{"event_id": row["event_id"], "team": teams.get(row["player_key"])} for row in state["fct_award"]]


def every_wrong_warehouse_is_noticed(evidence):
    """The questions of this stage must notice each wrong result, and no right one. So must the tests of the project."""
    for settings, builds, _, verdict in cases(evidence):
        for name, build in zip(("backfill", "refresh"), builds):
            wrong, found = verdict[name]["wrong"], verdict[name]
            noticed = any(found[question] for question in ("versions", "keys", "totals"))
            if bool(wrong) != noticed:
                yield f"{named(settings)}: the {name} is wrong in {wrong}, but the questions find {found}."
            if bool(wrong) != bool(build["failed_tests"]):
                yield f"{named(settings)}: the {name} is wrong in {wrong}, but dbt fails {build['failed_tests']}."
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
        if [(build["database"], build["first_load"], build["last_load"]) for build in history["builds"]] != [
                (build["database"], build["first_load"], build["last_load"]) for build in planned]:
            yield f"Seed {seed}: the run performed other builds."
            continue
        for number, (build, plan) in enumerate(zip(history["builds"], planned), 1):
            fresh = set(range(plan["first_load"], plan["last_load"] + 1))
            read = fresh if plan["database"] == "refresh" or plan.get("full_refresh") else read | fresh
            if "stop_before" in plan:
                if build["exit_status"] != -9 or not build["killed_before"]:
                    yield f"Seed {seed}, build {number}: it survived."
                elif build["mixed"]:
                    yield f"Seed {seed}, build {number}: the kill left {build['mixed']} half written."
                continue
            right = expected(*([row for row in rows if row["load"] in read] for rows in (pages, moves)))
            if build["exit_status"] or build["digest"] != state_digest(right):
                yield f"Seed {seed}, build {number}: another warehouse than the {len(read)} loads give."
        if history["same_keys"]:
            yield f"Seed {seed}: the full refresh changed the keys of {history['same_keys']}."


def builds_touch_only_what_is_new(evidence):
    """An increment may read only its loads, and may write only the rows of players about whom they say something."""
    for history in evidence["histories"]:
        for number, build in enumerate(history["builds"], 1):
            if not build["offered"]:
                yield f"Seed {history['request']['seed']}, build {number}: no decoys lay beside its loads."
            if build["disturbed"]:
                yield f"Seed {history['request']['seed']}, build {number}: it wrote to other rows of {build['disturbed']}."
        if sum(build["quiet_rows"] for build in history["builds"]) < 100:
            yield f"Seed {history['request']['seed']}: hardly any row had a reason to stay untouched."


def killed_builds_are_repaired_by_repeating_them(evidence):
    """Kill the backfill before each change that it makes. Its repetition must end like a build that nobody killed."""
    kills = [kill for part in evidence["kills"] for kill in part["kills"]]
    if not kills:
        return
    right = state_digest(expected(*raw_rows(project_files(), dict.fromkeys(SURPRISES, True))))
    died = [kill["exit_status"] == -9 and bool(kill["killed_before"]) for kill in kills]
    if [kill["kill"] for kill in kills] != list(range(1, len(kills) + 1)):
        yield "Some changes were skipped."
    if False not in died or any(died[died.index(False):]) or any(
            kill["exit_status"] for kill, dead in zip(kills, died) if not dead):
        yield "The kills did not reach the last change of the build."
    if not {"create", "alter", "delete", "drop", "COMMIT"} <= {(kill["killed_before"] or "").split(" ")[0] for kill in kills}:
        yield "Some kinds of statements never were the next one."
    for kill in kills:
        if "mixed" in kill["tables"].values():
            yield f"A kill before change {kill['kill']} left a table half written: {kill['tables']}."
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


def dbt_runs_in_isolation(evidence):
    for run in evidence["isolation"]:
        wanted = {**RESTRICTED, "shared_memory": "allowed"}  # its own, which no other container can see
        if run["seen"] != wanted:
            yield f"The probe saw {({name: value for name, value in run['seen'].items() if value != wanted[name]})}."
        if (run["own_marker_found"], run["other_marker_found"], run["limited"]) != (True, False, True):
            yield "The probe found the data of another project, or the limits do not hold."


CHECKS = {
    full_refresh_and_backfill_agree: "The backfill ends with the same rows as a full refresh",
    versions_follow_each_other: "The versions of each player follow each other without a gap or an overlap",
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
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started = time.monotonic()
    runs.identity()
    with tempfile.TemporaryDirectory(prefix="studio-warehouse-") as root:
        try:
            container.pin(container.RUNTIMES["dbt"])
            evidence = record(root)
        except (RuntimeError, ValueError) as error:
            sys.exit(f"The check could not finish. {error}")
    problems = assess(evidence)
    for name, found in problems.items():
        print(f"{'FAIL' if found else 'PASS'}  {name}", flush=True)
        for problem in found[:3]:
            print(f"      {problem}", file=sys.stderr, flush=True)
    if any(problems.values()):
        sys.exit(1)
    validate_evidence(evidence)
    print(f"Verified {sum(map(len, PLAN.values()))} recorded runs in {time.monotonic() - started:.1f} s.")
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(evidence, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
