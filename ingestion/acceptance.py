"""Reproduce the S2 acceptance check with real containers and write its evidence.

Run from the repository root:
    python -m ingestion.acceptance --output ingestion-evidence.json

The checks read recorded runs, so the site build and the tests repeat them on the published evidence. They ignore what
the worker says about itself. Other witnesses are the service with its own clock and the digests of its pages, Python's
HTTP client, the supervisor that sees how a worker ended and what it left in the database, SQLite with its commits, and
the host.
"""

import argparse
import functools
import hashlib
import itertools
import json
import queue
import random
import statistics
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

from ingestion.lab import CHOICES, FEED, project_files, read_feed
from ingestion.project.worker import INCREMENT
from ingestion.reconcile import deliveries, judge, refresh, replay, result_digest
from workspace_runner import container, runs
from workspace_runner.acceptance import TIDY, brief, require
from workspace_runner.lab import parameters_file
from workspace_runner.manifest import canonical, digest, files_digest, rows_digest, utc_now, validate
from workspace_runner.store import DEFAULT_LIMITS, Workspace, source_digests

RECORD = "python -m ingestion.acceptance --output docs/evidence/ingestion.json"
EXPECTED = {"awards": 3, "players": 2, "points": 25}  # From the build plan, not from any program.
AWARDS = {"A": (7, 8), "B": (7, 8), "C": (5, 9)}
SAFE = ("after_data", "with_data")
# The predictions below rest on these settings. A new default in parameters.json must not change them.
SETTINGS = {"seed": 42, "mode": "story", "page_size": 2, "retry_after": 1, "outage": False, "late_deliveries": 0}
CALM = {"rate_limit": False, "repeated_page": False, "crash": False}
STORM = {"mode": "storm", "page_size": 20}
TROUBLE = {"429", "503", "cut off", "page before", "older page"}
MAP = {**CALM, "mode": "crash_map"}
# Every run of the check. Withdrawals are crash maps over a feed that contradicts itself on its last page.
# A storm without kills makes workers finish every wait. Workers that die early never do.
PLAN = {
    "maps": [{**MAP, "save_cursor": order, "dedupe_key": key, "repeated_page": repeated}
             for order in CHOICES["save_cursor"]
             for key, repeated in (*((key, False) for key in CHOICES["dedupe_key"]), ("event_id", True))],
    "withdrawals": [{**MAP, "save_cursor": order, "dedupe_key": "event_id"} for order in SAFE],
    "storms": [{**STORM, "seed": seed, "crash": crash, "retry_after": 0 if crash else 3, "save_cursor": order}
               for seed, crash in ((1, False), (2, True), (3, True)) for order in SAFE],
    "outage": [{**CALM, "outage": True}],
    "slower": [{**CALM, "rate_limit": True, "retry_after": 2}],
    "later": [{**CALM, "late_deliveries": 1}],
    "matrix": [dict(zip(CHOICES, values)) for values in itertools.product(*CHOICES.values())],
}
PARALLEL = 4
LONGER = 5  # times the usual gap between two requests, on average after a failed answer
# The checks and the reconciliation run on the host, outside every manifest.
HOST_DIGEST = files_digest({path.name: digest(path.read_bytes()) for path in Path(__file__).parent.glob("[!.]*.py")})


# Recording

def settings_of(request):
    return {**json.loads(project_files()["parameters.json"]), **SETTINGS, **request}


def perform(project, request, runner):
    """Run one request. Return the full attempt and what the page and the checks need."""
    project.write("parameters.json", parameters_file(**settings_of(request)))
    attempt = runs.execute(project, runner=runner)
    return attempt, {"request": request, "attempt": brief(attempt)}


def record_story(project, request, runner):
    attempt, record = perform(project, request, runner)
    require(attempt)
    _, source, datasets = project.snapshot()
    if "timeline" in datasets:
        record.update(verdict=judge(datasets, refresh(read_feed(source))), verified_utc=utc_now())
    return {**record, "datasets": datasets}


def record_map(project, request, runner):
    """Shorten the crash map. Neighbouring statements share an entry if a kill had the same effect at each of them."""
    project.set_limits({**DEFAULT_LIMITS, "cpu_percent": 200, "timeout_seconds": 60})
    record = record_story(project, request, runner)
    datasets = record.pop("datasets")
    record.update(statements=[row["statement"] for row in datasets["statements"]], repaired=0, strayed_requests=0,
                  misheard_workers=0, pages_fit=True, points=[])

    def effect(point):
        timeline = point["timeline"]
        found, = witness(timeline, "supervisor", "found")
        return {"left": {name: value for name, value in found.items() if name in point["end"] and name != "repaired"},
                "asked": [answer["cursor"] for answer in answers_by_worker(timeline)[1]], "end": point["end"],
                "digest": result_digest(point)}

    for point in datasets["crash_map"]:
        record["repaired"] += witness(point["timeline"], "supervisor", "found")[0]["repaired"]
        record["strayed_requests"] += strayed(point["timeline"])
        record["misheard_workers"] += misheard(point["timeline"])
        record["pages_fit"] &= pages_fit(point)
    for _, group in itertools.groupby(datasets["crash_map"], key=lambda point: canonical(effect(point))):
        group = list(group)
        record["points"].append({**effect(group[0]), "numbers": [point["number"] for point in group], "statements": [
            witness(point["timeline"], "database", "next")[0]["statement"] for point in group]})
    return record


def contradicted_feed():
    """Contradict event B on a third page, after its award was saved. A full pass keeps only A and C."""
    feed = read_feed(project_files())
    return [*feed, {**feed[1], "points": 9, "ingested_at": "2026-01-05T10:05:00Z"}]


def record_withdrawal(project, request, runner):
    project.write(FEED, feed_file(contradicted_feed()))
    return record_map(project, request, runner)


def larger_feed(seed, awards=300):
    """Generate early and very late retries, events out of order, and contradictions in each field that can change."""
    chance, rows = random.Random(seed), []

    def moment(minute):
        return f"2026-01-{5 + minute // 1440:02}T{minute // 60 % 24:02}:{minute % 60:02}:{chance.randint(0, 59):02}Z"

    contradictions = (lambda row: {"points": row["points"] + 1}, lambda row: {"player": row["player"] + 1},
                      lambda row: {"event_time": moment(2000)},
                      lambda row: {"source_partition": row["source_partition"] + 1})
    for number in range(awards):
        contradicted = number % 25 == 7
        # Two neighbours differ only in the case of their letter. A player with a single award disappears from the
        # totals when that award is withdrawn. The sum of the large awards needs more than 32 bits.
        row = {"event_id": f"{'Ee'[number % 2]}{number // 2:04}",
               "player": 1000 + number if contradicted else chance.randint(1, 200), "points": chance.randint(1, 20),
               "event_time": moment(max(0, number - chance.choice((0, 0, 0, 90)))),
               "ingested_at": moment(number), "schema_version": 1, "source_partition": chance.randint(0, 3)}
        if number % 50 == 3:
            row.update(player=7, points=2_000_000_000)
        rows.append((number, row))
        later = number + chance.choice((chance.randint(1, 60), 200))
        if contradicted:
            change = contradictions[number // 25 % 4](row)
            rows.append((later, {**row, "ingested_at": moment(later), **change}))
        elif chance.random() < 0.15:
            rows.append((later, {**row, "ingested_at": moment(later)}))
    return [row for _, row in sorted(rows, key=lambda entry: entry[0])]


def feed_file(rows):
    return "".join(canonical(row) + "\n" for row in rows).encode("ascii")


def record_storm(project, request, runner):
    """Keep counts and digests of the larger feed. Its rows would fill the evidence without telling more."""
    project.write(FEED, feed_file(larger_feed(request["seed"])))
    record = record_story(project, request, runner)
    datasets = record.pop("datasets")
    timeline, pages = datasets["timeline"], datasets["raw_pages"]
    statuses = [ended["status"] for ended in witness(timeline, "supervisor", "ended")]
    ends = witness(timeline, "supervisor", "found")
    return {
        **{name: record[name] for name in ("request", "attempt", "verified_utc")},
        "trouble": dict(Counter(filter(None, map(trouble, witness(timeline, "service"))))),
        "kills": statuses.count(-9), "gave_up": statuses.count(1),
        "places": len({found["pages"] for found in ends} - {0}),
        "repaired": sum(found["repaired"] for found in ends), **waits(timeline),
        "kept_pages": len(pages), "pages_fit": pages_fit(datasets), "strayed_requests": strayed(timeline),
        "misheard_workers": misheard(timeline),
        "most_rows_in_a_commit": max((commit["rows"] for commit in witness(timeline, "database", "commit")), default=0),
        "conflicts": len({row["event_id"] for row in datasets["quarantine"]}),
        "saved_cursor": datasets["saved_cursor"], "digest": result_digest(datasets),
        "replay_digest": replayed(tuple(page["body"] for page in pages), "event_id"),
        "refresh_digest": result_digest(refresh(deliveries(pages))),
    }


def record_outage(project, request, runner):
    """Publish a complete result. Then let the service stay down, so that the next sync must give up."""
    before = record_story(project, CALM, runner)
    attempt, record = perform(project, request, runner)
    manifest, _, datasets = project.snapshot()
    errors = [line for line in attempt["log"].splitlines() if line.startswith("RuntimeError: ")]
    return {**record, "errors": errors, "current": {
        "before": before["attempt"]["manifest"]["run_id"], "after": manifest["run_id"],
        "digest": result_digest(datasets)}}


RECORDERS = {"maps": record_map, "withdrawals": record_withdrawal, "storms": record_storm, "outage": record_outage}


def record(root, runner=container.run, plan=PLAN, files=None):
    """Perform a plan. Each request owns a new project, and requests that run together never share a workspace."""
    lanes, numbers, files = queue.SimpleQueue(), itertools.count(), files or project_files()
    for lane in range(PARALLEL):
        lanes.put(Path(root) / f"lane-{lane}")

    def task(name, request):
        lane = lanes.get()
        try:
            project = Workspace(lane).create(f"ingestion-{next(numbers)}", files)
            return RECORDERS.get(name, record_story)(project, request, runner)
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


# Reading the witnesses

def witness(timeline, actor, event=None):
    return [entry for entry in timeline if entry["actor"] == actor and event in (None, entry["event"])]


def answers(story):
    return witness(story["datasets"]["timeline"], "service")


def facts(timeline):
    """Leave out what the worker says about itself, whatever it calls it."""
    return [entry for entry in timeline if entry["actor"] != "worker"]


def answers_by_worker(timeline, actor="service"):
    workers = []
    for entry in facts(timeline):
        if entry["event"] == "started":
            workers.append([])
        elif entry["actor"] == actor:
            workers[-1].append(entry)
    return workers


def place(cursor):
    return int(cursor.partition("-")[2] or 0)


def trouble(answer):
    """Name what the service did wrong by the facts in its log. Only for a cut-off answer it needs its own word."""
    if answer["status"] != 200:
        return str(answer["status"])
    if answer.get("fault") == "cut_off":
        return "cut off"
    ahead = place(answer["next_cursor"]) - place(answer["cursor"])
    return "older page" if ahead < 0 else "page before" if answer["deliveries"] and not ahead else None


def kept(pages):
    return [(page["cursor"], hashlib.sha256(page["body"].encode()).hexdigest()) for page in pages]


def pages_fit(datasets):
    """The database must keep each received page once, in order and as it came, except those that a kill destroyed."""
    received = []
    for entry in facts(datasets["timeline"]):
        if entry["event"] == "answer" and entry.get("deliveries") and entry.get("fault") != "cut_off":
            received.append((entry["cursor"], entry["sha256"]))
        elif entry["event"] == "found":
            del received[entry["pages"]:]
    pages = datasets["raw_pages"]
    return kept(pages) == received and [page["load"] for page in pages] == list(range(1, len(pages) + 1))


def misheard(timeline):
    """Count the workers whose HTTP client saw other answers than the service logged. A kill may hide the last one."""
    ends = [ended["status"] for ended in witness(timeline, "supervisor", "ended")]
    workers = zip(answers_by_worker(timeline), answers_by_worker(timeline, "client"), ends, strict=True)
    count = 0
    for sent, received, status in workers:
        sent = [(answer["status"], str(answer["retry_after"]) if "retry_after" in answer else None) for answer in sent]
        received = [(answer["status"], answer["retry_after"]) for answer in received]
        count += received != sent and not (status == -9 and received == sent[:-1])
    return count


def strayed(timeline):
    """Count requests that do not continue where the last complete answer points, or the saved cursor after a start."""
    saved = current = ""
    count = 0
    for entry in facts(timeline):
        if entry["event"] == "started":
            current = saved
        elif entry["event"] == "found":
            saved = entry["cursor"]
        elif entry["event"] == "ended" and entry["status"] == 0:
            saved = current
        elif entry["event"] == "answer":
            count += entry["cursor"] != current
            if "next_cursor" in entry and entry.get("fault") != "cut_off":
                current = entry["next_cursor"]
    return count


def waits(timeline):
    """Measure the gaps between requests by the clock of the service.

    Count those that ended before Retry-After was over. A pause after any other failure has no fixed length. It is
    compared with the gaps after good answers, because both grow on a slow computer.
    """
    usual, asked, early, pauses = [], 0, 0, []
    for answered in answers_by_worker(timeline):
        for answer, following in itertools.pairwise(answered):
            gap = following["at_ms"] - answer["at_ms"]
            if "retry_after" in answer:
                asked, early = asked + 1, early + (gap < 1000 * answer["retry_after"] - 1)  # Both times are rounded.
            else:
                good = answer["status"] == 200 and answer.get("fault") != "cut_off"
                (usual if good else pauses).append(gap)
    return {"asked_waits": asked, "early_requests": early, "pauses": len(pauses), "pause_ms": sum(pauses),
            "usual_gap_ms": statistics.median(usual or [0])}


def fits(state):
    """In every committed state, also in the one that a killed worker leaves, awards say what their events say."""
    totals = {}
    for _, player, points in state["awards"]:
        count, total = totals.get(player, (0, 0))
        totals[player] = (count + 1, total + points)
    return (all(AWARDS.get(event_id) == (player, points) for event_id, player, points in state["awards"])
            and state["totals"] == [[player, *totals[player]] for player in sorted(totals)])


def ids(state):
    return "".join(award[0] for award in state["awards"])


def stories(evidence, **wanted):
    return [story for story in evidence["matrix"]
            if all(story["request"][name] in (value if isinstance(value, tuple) else (value,))
                   for name, value in wanted.items())]


@functools.cache
def replayed(bodies, dedupe_key):
    """Return the digest of a replay, or what stopped it. Many choices keep the same pages, so replay them once."""
    try:
        return result_digest(replay([{"load": load, "body": body} for load, body in enumerate(bodies, 1)], dedupe_key))
    except duckdb.Error as error:
        return f"DuckDB stopped: {error}"


def predicted(request):
    """Work out on paper which events each design must end with. No program under test takes part."""
    first, last = ["A", "B"], ["A", "C"]
    pages = [first, *([first] if request["repeated_page"] else [])]
    copies = {"after_data": 2, "with_data": 1, "before_data": 0}[request["save_cursor"]] if request["crash"] else 1
    kept = [event_id for page in pages + [last] * copies for event_id in page]
    if request["dedupe_key"] == "none":
        return sorted(kept)
    same = AWARDS.get if request["dedupe_key"] == "player_points" else str
    return sorted({same(event_id): event_id for event_id in reversed(kept)}.values())


# Checks. Each one yields a sentence for every problem that it finds. They judge what is there, and
# validate_evidence() makes sure that nothing is missing.

def rate_limit_is_waited_out(evidence):
    for story in [*stories(evidence, rate_limit=True), *evidence["slower"]]:
        asked, seconds = answers(story), story["attempt"]["manifest"]["parameters"]["retry_after"]
        refused = [(index, answer["retry_after"]) for index, answer in enumerate(asked) if answer["status"] == 429]
        if refused != [(0, seconds)]:
            yield f"{story['request']}: the service must refuse the first request for {seconds} s and no other."
        elif asked[1]["at_ms"] - asked[0]["at_ms"] < 1000 * seconds - 1:  # Both times are rounded.
            yield f"{story['request']}: the worker came back too early."
        if misheard(story["datasets"]["timeline"]):
            yield f"{story['request']}: the client received other answers than the service logged."


def repeated_page_is_counted_once(evidence):
    for story in stories(evidence, repeated_page=True, save_cursor=SAFE, dedupe_key="event_id"):
        places = {}
        for answer in answers(story):
            if answer["status"] == 200:
                places.setdefault(answer["sha256"], set()).add(answer["cursor"])
        twice = [(sha256, cursors) for sha256, cursors in places.items() if len(cursors) > 1]
        if len(twice) != 1 or {cursor for cursor, sha256 in kept(story["datasets"]["raw_pages"])
                               if sha256 == twice[0][0]} != twice[0][1]:
            yield f"{story['request']}: one page must be sent for two places and be kept for both."
        elif not story["verdict"]["exactly_once"]:
            yield f"{story['request']}: the repeated page changed the result."


def crash_before_cursor_update_is_recovered(evidence):
    promised = {"after_data": ("ABC", 2), "with_data": ("AB", 1)}
    for story in stories(evidence, crash=True, save_cursor=SAFE, dedupe_key="event_id"):
        timeline = story["datasets"]["timeline"]
        left = next(iter(witness(timeline, "supervisor", "found")),
                    {"awards": [], "totals": [], "cursor": "nobody died"})
        statuses = [ended["status"] for ended in witness(timeline, "supervisor", "ended")]
        stopped = [entry["statement"] for entry in witness(timeline, "database", "next")]
        asked = [[answer["cursor"] for answer in worker] for worker in answers_by_worker(timeline)[1:]]
        last = [page["cursor"] for page in story["datasets"]["raw_pages"] if '"has_more":false' in page["body"]]
        awards, copies = promised[story["request"]["save_cursor"]]
        for right, problem in (
            (statuses == [-9, 0, 0] and stopped == ["INSERT INTO saved_cursor"],
             "the worker did not die before its cursor update"),
            ((ids(left), left["cursor"]) == (awards, "after-2") and fits(left), "the kill left another state"),
            (asked == [["after-2"], ["after-4"]], "the successor did not read the last page again"),
            (last == ["after-2"] * copies, "the last page was not kept as often as it was saved"),
            (story["datasets"]["saved_cursor"] == [{"source": "rewards", "cursor": "after-4"}],
             "the cursor did not reach the end"),
            (story["verdict"]["exactly_once"], "the recovery changed the result"),
        ):
            if not right:
                yield f"{story['request']}: {problem}."


def all_faults_together_lose_nothing(evidence):
    """The gate of this stage: a 429, a repeated page and a crash before the cursor update in one run."""
    for story in stories(evidence, rate_limit=True, repeated_page=True, crash=True, save_cursor=SAFE,
                         dedupe_key="event_id"):
        awards = [(row["event_id"], (row["player"], row["points"])) for row in story["datasets"]["awards"]]
        verdict = story["verdict"]
        if awards != list(AWARDS.items()) or verdict["observed"] != EXPECTED or not verdict["exactly_once"]:
            yield f"{story['request']}: {verdict}"


def every_choice_ends_as_predicted(evidence):
    """Unsafe designs must fail in exactly the way that theory says. Otherwise the check could not detect them."""
    for story in stories(evidence):
        request, timeline = story["request"], story["datasets"]["timeline"]
        seen = set(map(trouble, answers(story)))
        happened = {"rate_limit": "429" in seen, "repeated_page": "page before" in seen,
                    "crash": any(witness(timeline, "supervisor", "found"))}
        if any(request[name] != value for name, value in happened.items()):
            yield f"{request}: the chosen faults did not happen, or others did."
        awards = sorted(row["event_id"] for row in story["datasets"]["awards"])
        if awards != predicted(request) or story["verdict"]["wrong"]:
            yield f"{request}: ended with {awards} instead of {predicted(request)}, or with other content."
        if story["verdict"]["exactly_once"] != (awards == sorted(AWARDS)):
            yield f"{request}: the reconciliation missed the difference."
        if strayed(timeline):
            yield f"{request}: a request did not continue where the last answer or the saved cursor points."


def committed(order, results, cursors):
    """List what a kill can leave behind after each write of a design: awards, contradictions, pages and the cursor."""
    states = [(*results[0], 0, cursors[0])]
    for before, after in itertools.pairwise(range(len(results))):
        if order != "with_data":
            data, cursor = (after, before) if order == "after_data" else (before, after)
            states.append((*results[data], data, cursors[cursor]))
        states.append((*results[after], after, cursors[after]))
    return [state for state, _ in itertools.groupby(states[:-1])]  # Nobody dies after the last write.


def every_statement_can_be_the_last(evidence):
    """Compare every kill with the states between which its design moves, and its end with a full pass over the feed."""
    start, first, both, last = ("", ""), ("AB", ""), ("ABC", ""), ("AC", "B")
    lost = {}
    for found in [*evidence["maps"], *evidence["withdrawals"]]:
        request, points = found["request"], found["points"]
        order, dedupe_key = request["save_cursor"], request["dedupe_key"]
        if found in evidence["withdrawals"]:
            label, feed, results = "contradiction", contradicted_feed(), [start, first, both, last]
            cursors = ["", "after-2", "after-4", "after-5"]
            if found["attempt"]["manifest"]["input"]["files"] != {FEED: digest(feed_file(feed))}:
                yield f"{order}: the run read a feed without the contradiction."
        elif request["repeated_page"]:
            label, feed, results = "repeated page", read_feed(project_files()), [start, first, first, both]
            cursors = ["", "after-2", "after-2", "after-4"]
        else:
            label, feed, results = "reference feed", read_feed(project_files()), [start, first, both]
            cursors = ["", "after-2", "after-4"]
        label, right = f"{order}, {dedupe_key}, {label}", result_digest(refresh(feed))
        pages, titles = len(results) - 1, [" ".join(statement.split()[:3]) for statement in INCREMENT]
        writes = pages if order == "with_data" else 2 * pages
        least = Counter(["INSERT INTO raw_page", *titles, "INSERT INTO saved_cursor"] * pages
                        + ["BEGIN IMMEDIATE", "COMMIT"] * writes)
        killed = [kill for point in points for kill in zip(point["numbers"], point["statements"])]
        if killed != list(enumerate(found["statements"], 1)):
            yield f"{label}: some statements were skipped."
        if absent := least - Counter(found["statements"]):
            yield f"{label}: SQLite announced too few of these statements: {', '.join(absent)}."
        if not found["pages_fit"] or found["strayed_requests"] or found["misheard_workers"]:
            yield f"{label}: a run did not keep each page as it came, or lost its place in the feed."
        left = [state for state, _ in itertools.groupby(
            (ids(state), "".join(state["conflicts"]), state["pages"], state["cursor"])
            for state in (point["left"] for point in points))]
        if dedupe_key == "event_id" and left != committed(order, results, cursors):
            yield f"{label}: the kills left {left}."
        for point in points:
            left, asked, end = point["left"], [cursor for cursor, _ in itertools.groupby(point["asked"])], point["end"]
            kill = f"{label}: a kill before one of the statements {point['numbers']}"
            if not fits(left) or not fits(end):
                yield f"{kill} showed awards or totals that no event explains."
            ahead = sorted({cursor for cursor in cursors[:-1] if place(cursor) >= place(left["cursor"])}, key=place)
            if asked != (ahead or cursors[-1:]):  # Every sync asks at least once.
                yield f"{kill} made the successor ask for {asked} after {left['cursor'] or 'no cursor'}."
            if end["cursor"] != cursors[-1]:
                yield f"{kill} ended at the cursor {end['cursor']}."
            complete = (ids(end), point["digest"]) == (results[-1][0], right)
            if dedupe_key == "event_id" and order in SAFE and not complete:
                yield f"{kill} ended with {ids(end)} or with other content."
            if dedupe_key == "none" and order == "with_data" and ids(end) != "AABC":
                yield f"{kill} saved a page twice in one transaction."
            if dedupe_key == "event_id":
                lost[order] = lost.get(order, 0) + (not complete)
    if lost.get("before_data") == 0:
        yield "Saving the cursor first lost nothing, so these kills could not show a gap."


def next_sync_reads_only_what_is_new(evidence):
    for story in evidence["later"]:
        asked = [[(answer["cursor"], answer.get("deliveries")) for answer in worker]
                 for worker in answers_by_worker(story["datasets"]["timeline"])]
        if asked[1:] != [[("after-3", ["C"])]]:
            yield f"The second sync asked for {asked[1:]}."
        if story["datasets"]["saved_cursor"] != [{"source": "rewards", "cursor": "after-4"}]:
            yield f"The second sync left the cursor at {story['datasets']['saved_cursor']}."
        if story["verdict"]["different"]:
            yield f"The second sync left other rows than the full pass in {', '.join(story['verdict']['different'])}."


def kept_pages_rebuild_the_result(evidence):
    for story in stories(evidence):
        request, datasets = story["request"], story["datasets"]
        pages = datasets["raw_pages"]
        if not pages_fit(datasets):
            yield f"{request}: the database did not keep every page in order and as it came."
        if replayed(tuple(page["body"] for page in pages), request["dedupe_key"]) != result_digest(datasets):
            yield f"{request}: DuckDB rebuilt another result from the kept pages."


def larger_feed_survives_random_kills(evidence):
    for storm in evidence["storms"]:
        request, feed = storm["request"], larger_feed(storm["request"]["seed"])
        right = result_digest(refresh(feed))
        for holds, problem in (
            (storm["attempt"]["manifest"]["input"]["files"] == {FEED: digest(feed_file(feed))}, "read another feed"),
            (storm["digest"] == right, "lost, repeated or changed an event"),
            (storm["replay_digest"] == storm["refresh_digest"] == right, "cannot be rebuilt from its kept pages"),
            (storm["pages_fit"], "did not keep every page in order and as it came"),
            (storm["misheard_workers"] == 0, "received other answers than the service logged"),
            (storm["strayed_requests"] == 0, "lost its place in the feed"),
            # Close to the start, where kills can hold a storm for a while, an older page is the page before.
            (storm["trouble"].keys() | ({"older page"} if request["crash"] else set()) == TROUBLE,
             "did not meet every kind of trouble"),
            (storm["kills"] >= 3 <= storm["places"] if request["crash"]
             else (storm["kills"], storm["gave_up"]) == (0, 1), "did not have the right deaths"),
            (storm["early_requests"] == 0, "came back earlier than the service had asked"),
            (request["crash"] or storm["asked_waits"] > 0 < storm["pauses"]
             and storm["pause_ms"] > LONGER * storm["pauses"] * max(1, storm["usual_gap_ms"]),
             "hardly paused after failed answers"),
            (storm["conflicts"] == 12, "missed a contradiction"),
            (storm["saved_cursor"] == [{"source": "rewards", "cursor": f"after-{len(feed)}"}], "stopped early"),
            (STORM["page_size"] < storm["most_rows_in_a_commit"] <= 5 * STORM["page_size"] + 1,
             "wrote more or less than one page touches"),
        ):
            if not holds:
                yield f"{request}: the run {problem}."


def failed_sync_publishes_nothing(evidence):
    right = result_digest(refresh(read_feed(project_files())))
    for outage in evidence["outage"]:
        attempt, current = outage["attempt"], outage["current"]
        # The worker words its own error. Only the last one counts, which the supervisor took from the service's log.
        if attempt["reason"] != "The program exited with status 1." or outage["errors"][-1:] != [
                "RuntimeError: Worker 1 ended with status 1 after 6 failed answers in a row."]:
            yield f"The sync did not give up as it should: {attempt['reason']} {outage['errors']}"
        if current["after"] != current["before"] or current["before"] == attempt["manifest"]["run_id"]:
            yield "Readers saw another snapshot after the failed sync."
        if current["digest"] != right:
            yield "The snapshot before the failed sync differs from the full pass."


CHECKS = {
    all_faults_together_lose_nothing: "A 429, a repeated page and a killed worker in one run lose nothing",
    rate_limit_is_waited_out: "After a 429 the worker stays away for as long as the service asks",
    repeated_page_is_counted_once: "A page that arrives twice is kept twice and counted once",
    crash_before_cursor_update_is_recovered: "The successor of a killed worker continues at the saved cursor",
    every_statement_can_be_the_last: "Both safe designs recover from a kill before any of their SQL statements",
    every_choice_ends_as_predicted: "All 72 choices end as predicted, and the unsafe designs are caught",
    next_sync_reads_only_what_is_new: "The next sync reads only what is new",
    kept_pages_rebuild_the_result: "DuckDB rebuilds the same result from the kept pages",
    larger_feed_survives_random_kills: "A larger feed survives every kind of fault and random kills",
    failed_sync_publishes_nothing: "A sync that gives up leaves the last snapshot in place",
}


def assess(evidence):
    """Return the problems that each check finds."""
    return {check.__name__: list(check(evidence)) for check in CHECKS}


def validate_evidence(evidence):
    """Reject incomplete, inconsistent or outdated evidence before it can be published."""
    asked = {name: [entry["request"] for entry in evidence[name]] for name in PLAN}
    if evidence["kind"] != "recorded_local_execution" or asked != json.loads(json.dumps(PLAN)):
        raise ValueError("Incomplete ingestion evidence")
    if evidence != sealed(evidence):
        raise ValueError("Somebody edited the recorded ingestion evidence")
    if evidence["host"]["code"] != HOST_DIGEST:
        raise ValueError(f"Older checks judged the ingestion evidence. Record it again: {RECORD}")
    files = project_files()
    data, code = source_digests(files)
    expected, run_ids = refresh(read_feed(files)), set()
    for name in PLAN:
        for entry in evidence[name]:
            manifest = validate(entry["attempt"]["manifest"])
            if ((manifest["code"]["runner_digest"], manifest["dependencies"]["image"], manifest["code"]["digest"])
                    != (runs.RUNNER_DIGEST, container.IMAGE, code)
                    or name not in ("withdrawals", "storms") and manifest["input"]["files"] != data):
                raise ValueError(
                    f"Ingestion evidence describes older code, input or runtime. Record it again: {RECORD}")
            if entry["attempt"]["cleanup"] != TIDY:
                raise ValueError("A recorded ingestion run was not cleaned up")
            if ({"seed": manifest["seed"], **manifest["parameters"]} != settings_of(entry["request"])
                    or manifest["status"] != ("failed" if name == "outage" else "succeeded")):
                raise ValueError(f"A manifest does not belong to its request: {entry['request']}")
            if "datasets" in entry and (rows_digest(entry["datasets"]) != manifest["output"]["digest"]
                                        or judge(entry["datasets"], expected) != entry["verdict"]):
                raise ValueError(f"Recorded rows or their verdict were changed: {entry['request']}")
            run_ids.add(manifest["run_id"])
    if len(run_ids) != sum(map(len, PLAN.values())):
        raise ValueError("One recorded run stands for several requests")
    for name, problems in assess(evidence).items():
        if problems:
            raise ValueError(f"Ingestion evidence fails {name}: {problems[0]}")
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, help="Write evidence to this JSON file")
    arguments = parser.parse_args()
    started = time.monotonic()
    runs.identity()
    with tempfile.TemporaryDirectory(prefix="studio-ingestion-") as root:
        try:
            evidence = record(root)
        except RuntimeError as error:
            sys.exit(f"The check could not finish. {error}")
    problems = assess(evidence)
    for name, found in problems.items():
        print(f"{'FAIL' if found else 'PASS'}  {name}", flush=True)
        for problem in found[:3]:
            print(f"      {problem}", file=sys.stderr, flush=True)
    if any(problems.values()):
        sys.exit(1)
    validate_evidence(evidence)
    maps = [*evidence["maps"], *evidence["withdrawals"]]
    print(f"Verified {sum(map(len, PLAN.values()))} recorded runs in {time.monotonic() - started:.1f} s. "
          f"{sum(found['repaired'] for found in maps)} of {sum(len(found['statements']) for found in maps)} "
          "kills between SQL statements left a half-written file.")
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(json.dumps(evidence, separators=(",", ":"), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
