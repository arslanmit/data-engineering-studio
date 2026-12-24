"""Judge a published warehouse without dbt and without any SQL of the project.

expected() works out the right tables in plain Python from the raw rows. audit() asks the questions that a team can also
ask when nobody has the right tables: do the versions follow each other and the moves, do the keys fit, do the totals
match the source?
"""

import functools
from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import groupby, zip_longest

from ingestion.reconcile import deliveries, replay
from warehouse.lab import TABLES
from workspace_runner.manifest import canonical, digest

FIRST, LAST = "1900-01-01T00:00:00Z", "9999-12-31T00:00:00Z"
CALENDAR = (date(2026, 1, 1), date(2026, 2, 1))  # the first day, and the first day after the calendar
# What the questions compare. An empty value here is always wrong, and nothing can be compared with it.
COMPARED = {"dim_player": ("player_key", "player", "team", "valid_from", "valid_to"),
            "fct_award": ("event_id", "player", "player_key", "date_key", "event_time"), "team_points": ("awards", "points")}


def variants(rows, key, irrelevant):
    """Return the rows of every ID that never contradicts itself, and all different rows of the other IDs."""
    found = defaultdict(list)
    for row in rows:
        content = {name: value for name, value in row.items() if name not in irrelevant}
        if content not in found[row[key]]:
            found[row[key]].append(content)
    return ([same[0] for same in found.values() if len(same) == 1],
            [row for different in found.values() if len(different) > 1 for row in different])


def history(player, moves):
    """List the teams of one player from the first to the last moment."""
    teams = {FIRST: "Unknown"}
    for move in sorted(moves, key=lambda move: (move["moved_at"], move["move_id"])):
        teams[move["moved_at"]] = move["team"]  # A second move in the same moment replaces the first.
    starts = [next(same) for _, same in groupby(teams.items(), key=lambda start: start[1])]
    return [{"player": player, "team": team, "valid_from": start, "valid_to": following[0] if following else LAST}
            for (start, team), following in zip_longest(starts, starts[1:])]


def expected(pages, moves, calendar=CALENDAR):
    """Work out the tables that these raw rows must lead to. An award names its version instead of a key."""
    awards, contradictions = variants(deliveries(pages), "event_id", {"ingested_at"})
    moves, _ = variants(moves, "move_id", {"ingested_at", "load"})
    players = {row["player"] for row in awards + moves}
    versions = {player: history(player, [move for move in moves if move["player"] == player]) for player in players}
    facts, totals = [], defaultdict(list)
    for award in awards:
        version = [version for version in versions[award["player"]] if version["valid_from"] <= award["event_time"]][-1]
        facts.append({**{name: award[name] for name in ("event_id", "player", "points", "event_time")},
                      "date_key": award["event_time"][:10], "team": version["team"], "valid_from": version["valid_from"]})
        totals[award["event_time"][:10], version["team"]].append(award)
    days = [calendar[0] + timedelta(number) for number in range((calendar[1] - calendar[0]).days)]
    return {
        "dim_player": [version for found in versions.values() for version in found],
        "dim_date": [{"date_key": str(day), "week_start": str(day - timedelta(day.weekday())),
                      "month_start": str(day.replace(day=1))} for day in days],
        "fct_award": facts, "quarantine": contradictions,
        "team_points": [{"date_key": day, "team": team, "awards": len(found), "points": sum(row["points"] for row in found),
                         "players": len({row["player"] for row in found})} for (day, team), found in totals.items()],
    }


def resolve(state):
    """Replace each key by the version that it points to, and drop the number of the build."""
    versions = defaultdict(list)
    for version in state["dim_player"]:
        versions[version["player_key"]].append(version)

    def award(row):
        found = versions[row["player_key"]]
        version = found[0] if len(found) == 1 else {"team": None, "valid_from": None}
        return {**{name: value for name, value in row.items() if name not in ("player_key", "build")},
                "team": version["team"], "valid_from": version["valid_from"]}

    return {**state, "fct_award": [award(row) for row in state["fct_award"]], "dim_player": [
        {name: version[name] for name in ("player", "team", "valid_from", "valid_to")} for version in state["dim_player"]]}


def lines(rows, without=()):
    """Bring rows into an order that does not depend on the database."""
    return sorted(canonical({name: value for name, value in row.items() if name not in without}) for row in rows)


def differences(state, other, without=()):
    """Name the tables that do not hold the same rows."""
    return [name for name in TABLES if lines(state[name], without) != lines(other[name], without)]


def state_digest(state):
    """Identify what a state says. Resolve it first, if its keys and build numbers may have any value."""
    return digest("\n".join(f"{name}\t{line}" for name in TABLES for line in lines(state[name])).encode("ascii"))


def whole(state, table):
    """Return the rows of a table that can be compared."""
    return [row for row in state[table] if None not in map(row.get, COMPARED[table])]


def empty(state, table, column, nameless):
    """Name the other rows by one of their columns."""
    return {nameless if row[column] is None else row[column] for row in state[table] if None in map(row.get, COMPARED[table])}


def unchained(state):
    """Name the players whose versions leave a gap, overlap, share a key or hold an empty value."""
    versions, keys = defaultdict(list), Counter(version["player_key"] for version in state["dim_player"])
    for version in whole(state, "dim_player"):
        versions[version["player"]].append(version)
    broken = empty(state, "dim_player", "player", "a player without a number")
    for player, found in versions.items():
        found.sort(key=lambda version: (version["valid_from"], version["valid_to"]))
        ends = [FIRST, *(version["valid_to"] for version in found)]
        starts = [*(version["valid_from"] for version in found), LAST]
        if ends != starts or any(version["valid_from"] >= version["valid_to"] or keys[version["player_key"]] > 1
                                 for version in found):
            broken.add(player)
    return broken


def strayed(state, moves):
    """Name the players whose versions do not show a move, or show a team that no move has brought."""
    sure = sorted(variants(moves, "move_id", {"ingested_at", "load"})[0], key=lambda move: move["move_id"])
    latest = {(move["player"], move["moved_at"]): move["team"] for move in sure}  # The higher ID replaces the lower one.
    versions = whole(state, "dim_player")
    lost = {player for (player, moment), team in latest.items() if {team} != {
        version["team"] for version in versions
        if version["player"] == player and version["valid_from"] <= moment < version["valid_to"]}}
    return lost | {version["player"] for version in versions
                   if latest.get((version["player"], version["valid_from"])) != version["team"]
                   and (version["team"], version["valid_from"]) != ("Unknown", FIRST)}


def audit(state, pages, moves):
    """Return the players whose versions do not follow each other or the moves, the awards with a wrong key, and the
    totals that do not match.
    """
    keys, days = Counter(version["player_key"] for version in state["dim_player"]), {row["date_key"] for row in state["dim_date"]}
    known = {version["player_key"]: version for version in whole(state, "dim_player") if keys[version["player_key"]] == 1}
    misled = [row["event_id"] for row in whole(state, "fct_award") if not (
        (version := known.get(row["player_key"])) and version["player"] == row["player"]
        and version["valid_from"] <= row["event_time"] < version["valid_to"]
        and row["date_key"] == row["event_time"][:10] and row["date_key"] in days)]
    misled += empty(state, "fct_award", "event_id", "an award without an ID")
    source, stored = replayed(tuple(page["body"] for page in pages)), {}
    for row in state["fct_award"]:
        if None not in (row["player"], row["points"]):  # An award can have no key and still count for its player.
            awards, points = stored.get(row["player"], (0, 0))
            stored[row["player"]] = (awards + 1, points + row["points"])
    totals = [f"player {player}" for player in sorted(source.keys() | stored.keys())
              if source.get(player) != stored.get(player)]
    teams = whole(state, "team_points")
    reported = [sum(row[name] for row in teams) for name in ("awards", "points")]
    if len(teams) < len(state["team_points"]) or reported != [sum(found) for found in zip((0, 0), *source.values())]:
        totals.append("teams")
    broken = unchained(state) | strayed(state, moves)
    return {"versions": sorted(broken, key=lambda player: (isinstance(player, str), player)), "keys": sorted(misled),
            "totals": totals}


def failing_tests(state, pages, moves):
    """Name the tests of the dbt project that must find a problem in this state."""
    def content(rows):
        return {(row["event_id"], row["player"], row["points"], row["event_time"]) for row in rows}

    found, accepted = audit(state, pages, moves), variants(deliveries(pages), "event_id", {"ingested_at"})[0]
    return sorted(name for name, failed in {
        "awards_fit_their_keys": found["keys"], "awards_match_the_deliveries": content(state["fct_award"]) != content(accepted),
        "team_points_add_up": "teams" in found["totals"], "versions_follow_each_other": unchained(state),
        "versions_follow_the_moves": strayed(state, moves),
        "unique_fct_award_event_id": len({row["event_id"] for row in state["fct_award"]}) < len(state["fct_award"]),
    }.items() if failed)


@functools.cache
def replayed(bodies):
    """Let the ingestion stage count the awards and points of each player on these pages, with its own SQL."""
    pages = [{"load": load, "body": body} for load, body in enumerate(bodies, 1)]
    return {row["player"]: (row["awards"], row["points"]) for row in replay(pages)["player_totals"]}


def judge(backfill, refresh, pages, moves, calendar=CALENDAR):
    """Compare a backfilled warehouse with a full refresh, and both with the right tables."""
    right = expected(pages, moves, calendar)
    return {"differ": differences(backfill, refresh, without=("build",)),
            "backfill": {**audit(backfill, pages, moves), "wrong": differences(resolve(backfill), right)},
            "refresh": {**audit(refresh, pages, moves), "wrong": differences(resolve(refresh), right)},
            "expected": right["team_points"]}
