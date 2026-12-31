"""Collect the few recorded numbers that the pictures of the labs draw.

Every value comes from the evidence, from a pipeline run or from the source of a test program.
The public build writes the result as pictures.json, and the local Studio serves the same data.
"""

import json
import re
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def kills():
    """What is lost when the ingestion worker dies before each of its SQL statements, for the three cursor orders."""
    recorded = read(EVIDENCE / "ingestion.json")["maps"]
    orders = {}
    for order in ("before_data", "after_data", "with_data"):
        found = next(entry for entry in recorded if entry["request"]["save_cursor"] == order
                     and entry["request"]["dedupe_key"] == "event_id" and not entry["request"]["repeated_page"])
        lost = {}
        for point in found["points"]:
            kept = Counter(award[0] for award in point["end"]["awards"])
            for number in point["numbers"]:
                lost[number] = sorted(name for name in "ABC" if kept[name] != 1)
        # One group is one transaction. Its name says what the transaction saves.
        groups, start = [], None
        for number, statement in enumerate(found["statements"], start=1):
            words = " ".join(statement.split())
            if words.startswith("BEGIN"):
                start, names = number, set()
            if start is None:
                continue
            names |= {name for name in ("raw_page", "saved_cursor") if name in words}
            if words == "COMMIT":
                kind = {(): "tables", ("raw_page",): "data", ("saved_cursor",): "cursor"}.get(tuple(sorted(names)), "both")
                groups.append([start, number, kind])
                start = None
        if sorted(lost) != list(range(1, len(found["statements"]) + 1)):
            raise ValueError("The record does not cover each statement")
        orders[order] = {"lost": [lost[number] for number in sorted(lost)], "groups": groups}
    return orders


def offsets():
    run = read(EVIDENCE / "streaming.json")
    case = run["cases"]["baseline"]
    return {"cap": run["cap"], "events": case["events"], "first": case["recovery"]["first_committed"],
            "group_before": case["group_lag_before"], "group_after": case["group_lag_after"], "peak": case["peak_stream_lag"]}


def watermark():
    """The JSON has the results. The event times stand only in the test program."""
    recorded = read(EVIDENCE / "resilience.json")["spark"]["watermark"]
    source = (ROOT / "streaming/bench/src/main/scala/CrashLab.scala").read_text(encoding="utf-8")
    batches = [[int(second) for second in found.split(",")]
               for found in re.findall(r'writeTimes\(root, "[\w-]+\.json", Seq\(([\d, ]+)\)\)', source)]
    behind = int(recorded["watermark_before_late"][17:19])
    if max(batches[0]) - recorded["delay_seconds"] != behind or recorded["dropped_late"] != 1 or recorded["accepted_late"] != 1:
        raise ValueError("The event times of the test do not fit the recorded watermark")
    return {"batches": batches, "delay": recorded["delay_seconds"], "behind": behind}


def runs():
    return [{"id": entry["id"], "plans": [{"label": entry[side]["label"], "ms": [sample["elapsed_ms"] for sample in entry[side]["samples"]]}
                                         for side in ("baseline", "optimized")]}
            for entry in read(ROOT / "lakehouse/execution/evidence.json")["experiments"]]


def delta():
    recorded = read(ROOT / "lakehouse/performance/evidence.json")["delta_exercise"]
    merge = next(entry["operation_metrics"] for entry in recorded["history"] if entry["operation"] == "MERGE")
    return {"rows": recorded["rows"], "versions": [{name: entry["actions"].get(name, 0) for name in ("add", "remove")} for entry in recorded["transactions"]],
            "updated": int(merge["numTargetRowsUpdated"]), "copied": int(merge["numTargetRowsCopied"]),
            "points": [recorded["time_travel_points"], recorded["latest_points"]]}


def late(reports=None):
    """The build has the three runs of the reliability lab already and passes them on."""
    if reports is None:
        from pipeline.reliability import run
        reports = {case: run(case) for case in ("late", "missing", "corrupt")}
    return {case: {key: report[key] for key in ("gate", "blocked_reason", "before", "after", "recovery_statuses")}
            for case, report in reports.items()}


def pointer():
    cancelled = read(EVIDENCE / "workspace.json")["facts"]["cancel"]
    return {"staged": cancelled["staged_rows"], "awards": cancelled["summary"]["awards"], "points": cancelled["summary"]["points"]}


def actives():
    """One row for each player and one sign for each day: did the player show up?"""
    from pipeline.analytics import SEEDS
    import csv
    with (SEEDS / "players.csv").open(encoding="utf-8", newline="") as file:
        players = sorted(csv.DictReader(file), key=lambda row: (row["signup_date"], row["player_id"]))
    seen = {}
    with (SEEDS / "events.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            seen.setdefault(row["player_id"], set()).add(row["event_at"][:10])
    days = sorted(set().union(*seen.values()))
    first, last = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    span = [(first + timedelta(days=offset)).isoformat() for offset in range((last - first).days + 1)]
    return {"first": span[0], "last": span[-1], "days": len(span),
            "players": ["".join("1" if day in seen.get(player["player_id"], ()) else "0" for day in span) for player in players]}


def drift():
    recorded = read(ROOT / "delivery/evidence.json")["terraform"]
    return {"exits": [recorded["initial_plan_exit"], recorded["unchanged_plan_exit"], recorded["drift_plan_exit"], recorded["unchanged_plan_exit"]],
            "recovered": recorded["recovered"], "environments": recorded["environments"]}


def teams():
    """Which team got the awards of player 7, before and after the late news of an earlier move."""
    recorded = read(EVIDENCE / "warehouse.json")
    moves = [json.loads(line) for line in (ROOT / "warehouse/project/input/moves.jsonl").read_text(encoding="utf-8").splitlines()]
    news = next(move for move in moves if move["load"] == 7)

    def result(design, late):
        """The last build of the database that was filled again, without the two other surprises."""
        step = next(index for index, build in enumerate(design["builds"]) if build["database"] == "backfill"
                    and [build.get(name) for name in ("late_award", "contradiction", "late_move")] == [False, False, late])
        tables = {name: recorded["tables"][number] for name, number in design["tables"][step].items()}
        versions = {row["player_key"]: row for row in tables["dim_player"]}
        spans = sorted([row["team"], row["valid_from"][11:16] if row["valid_from"][:10] == "2026-01-05" else "",
                        row["valid_to"][11:16] if row["valid_to"][:10] == "2026-01-05" else ""]
                       for row in tables["dim_player"] if row["player"] == 7 and row["valid_from"] < row["valid_to"] and row["team"] != "Unknown")
        return {"spans": spans, "awards": sorted([row["event_id"], row["event_time"][11:16], versions[row["player_key"]]["team"]]
                                                 for row in tables["fct_award"] if row["player"] == 7)}

    designs = {design["request"]["versions"]: design for design in recorded["designs"] if design["request"]["awards"] == "replace_players"}
    return {"moved": news["moved_at"][11:16], "arrived": news["ingested_at"][11:16],
            **{name: [result(designs[name], late) for late in (False, True)] for name in ("rebuild", "close_current")}}


def swap():
    """What the readers see when the process dies while it publishes the second release, for two ways to switch."""
    from release import acceptance
    order = ("dim_date", "dim_player", "fct_award", "quarantine", "team_points")
    views = {"window 1": "old", "window 2": "new"}
    found = {}
    for run in acceptance.unpack(read(EVIDENCE / "release.json"))["maps"]:
        points = []
        for point in acceptance.crash_points(run):
            if (point["phase"], point["command"]) != ("window_2", "publish"):
                continue
            view = views.get(point["views"][0], "broken")
            written = next((Path(path).stem for path in point["paths"] if path.startswith("served/") and path.endswith(".jsonl")), None)
            at = order.index(written) if written else 0 if view == "old" else len(order)
            points.append({"view": view, "tables": ["new"] * at + ["cut" if point["bytes"] else "old"] * (written is not None)
                           + ["old"] * (len(order) - at - (written is not None))})
        found[run["request"]["switch"]] = points
    return found


def cohorts():
    """The points that each day of each cohort has left after each build, for two ways to book the late refund."""
    from metrics import acceptance, lab
    runs = {run["request"]["refunds"]: run for run in acceptance.unpack(read(EVIDENCE / "metrics.json"))["designs"]
            if run["request"]["day"] == "utc"}
    chosen = {"split_refund": False, "late_refund": True}
    pages, refunds = lab.raw_rows(lab.project_files(), chosen)
    award = next(row for page in pages for row in json.loads(page["body"])["deliveries"] if row["event_id"] == "D")
    refund = next(row for row in refunds if row["event_id"] == "D")

    def left(run):
        story = next(story for case, story in acceptance.told(run) if case == chosen)
        return [[[row["cohort_day"], str(date.fromisoformat(row["cohort_day"]) + timedelta(row["day_number"])), row["net_points"]]
                 for row in report["cohort_day"]] for _, report, _ in story]

    return {"points": refund["points"], "earned": award["event_time"][:10], "arrived": refund["ingested_at"][:10],
            **{name: left(runs[name]) for name in ("award_day", "arrival_day")}}


def lists():
    """What stands in both environments and in each state, before and after somebody builds staging: with one state for both, and with one each."""
    from cluster import acceptance
    names = {"ConfigMap": "program", "Secret": "password", "PersistentVolumeClaim": "ledger", "Deployment": "worker"}
    stories = {run["request"]["state"]: run["datasets"] for run in read(EVIDENCE / "cluster.json")["stories"]
               if run["request"]["incident"] == "state" and not run["request"]["slip"]}

    def moment(rows, step):
        seen = {row["environment"]: row for row in rows["seen"] if row["step"] == step}
        return {"rooms": {environment: {"things": [name for kind, name in names.items() if any(thing[0] == kind for thing in seen[environment]["objects"])],
                                        "awards": [award["event_id"] for award in seen[environment]["awards"]]} for environment in acceptance.ENVIRONMENTS},
                "states": [{"holds": [[names[kind], room.removeprefix("rewards-")] for kind, room, _ in state["holds"]]}
                           for state in rows["states"] if state["step"] == step]}

    def design(rows):
        before, after = (next(row for row in rows["steps"] if (row["event"], row["environment"]) == ("build", environment))
                         for environment in acceptance.ENVIRONMENTS)
        return {"moments": [moment(rows, row["step"]) for row in (before, after)], "planned": after["planned"]}

    return {name: design(stories[name]) for name in ("one_state", "own_state")}


def kinds():
    """The measured numbers of the atlas picture, and the players of the invented game."""
    lost = [names for names in kills()["before_data"]["lost"]]
    return {"events": offsets()["events"], "kills": [sum(map(bool, lost)), len(lost)],
            "cached": min(next(entry for entry in runs() if entry["id"] == "cache")["plans"][1]["ms"]),
            "weekly": sum("1" in days[-7:] for days in actives()["players"])}


def signals():
    from pipeline.operations import simulations
    report = simulations()
    return {"thresholds": report["thresholds"], "simulations": {
        name: {"timeline": [{key: tick[key] for key in ("second", "stage", "arrivals", "capacity", "lag", "freshness_s", "health")} for tick in case["timeline"]]}
        for name, case in report["simulations"].items()}}


def pictures(reports=None):
    scenes = {make.__name__: make() for make in (kills, offsets, watermark, runs, delta, pointer, actives, teams, drift, swap, lists, cohorts, signals, kinds)}
    return {**scenes, "late": late(reports)}


def encode(reports=None):
    return json.dumps(pictures(reports), allow_nan=False, separators=(",", ":")).encode()


@lru_cache
def payload():
    """For the local Studio, which answers this request more than once."""
    return encode()
