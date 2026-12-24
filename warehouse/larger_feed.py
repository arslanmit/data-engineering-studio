"""Generate larger feeds and wild histories, and say what a build may touch.

The same seed always gives the same rows, so the checks can work out again what a recorded run must have read.
"""

import random
from datetime import UTC, datetime, timedelta

from ingestion.reconcile import deliveries
from workspace_runner.manifest import canonical


def hour(number, minute=0):
    return f"{datetime(2026, 1, 5, tzinfo=UTC) + timedelta(hours=number, minutes=minute):%Y-%m-%dT%H:%M:%SZ}"


def larger_input(seed, awards=78, size=5, players=40):
    """Generate four days of awards and moves. Many share a moment, because both happen at full hours.

    Most players appear in few loads, so a build has no news about them.
    """
    chance, sent, moves = random.Random(seed), [], []
    another = lambda row: {"player": row["player"] % players + 1}
    contradictions = (another, another, lambda row: {"points": row["points"] + 1}, another, lambda row: {"event_time": hour(97)},
                      lambda row: {"source_partition": 9}, another, lambda row: {"schema_version": 2})
    for number in range(awards):
        contradicted = number % 10 == 7
        # Neighbours differ only in the case of a letter. Some players lose their only award to a contradiction.
        row = {"event_id": f"{'Ee'[number % 2]}{number // 2:03}", "points": chance.randint(1, 20),
               "player": 1000 + number if contradicted and number % 4 == 3 else chance.randint(1, players),
               "event_time": hour(max(0, number * 96 // awards - chance.choice((0, 0, 0, 30))), chance.choice((0, 0, 17))),
               "schema_version": 1, "source_partition": chance.randint(0, 3)}
        if number % 50 == 3:
            # Together they need more than 32 bits.
            row.update(player=10, points=2_000_000_000, event_time=hour(30))
        elif number % 50 == 9:
            row["points"] = 0  # It is an award all the same.
        sent.append((number, row))
        if contradicted:
            sent.append((number + chance.randint(1, 60), {**row, **contradictions[number // 10](row)}))
        elif chance.random() < 0.2:
            sent.append((number + chance.randint(1, 60), row))
    # Cases that chance may not bring. Each entry: place, event, player, points and hour.
    sent += [(place, {"event_id": event_id, "player": player, "points": points, "event_time": hour(moment),
                      "schema_version": 1, "source_partition": 0}) for place, event_id, player, points, moment in (
        (-1, "E900", 9, 5, 40), (-1, "E900", 9, 6, 40),  # contradicts itself on one page
        (10, "E901", 9, 5, 360), (60, "E901", 9, 6, 360),  # A day loses its only award.
        (30, "E902", 50, 5, 11), (31, "E903", 50, 5, 15),  # one player, two stays in one team, one day
        (15, "E904", 60, 1, 11), (40, "E904", 60, 2, 11), (65, "E904", 60, 3, 11),  # three versions of one award
        (33, "E905", 60, -4, 12))]  # somebody loses points
    feed = [{**row, "ingested_at": hour(place)} for place, row in sorted(sent, key=lambda entry: entry[0])]
    pages, places = [], [(start, min(start + size, len(feed))) for start in range(0, len(feed), size)]
    places.insert(5, (places[5][0], places[5][0]))  # An empty page brings nothing.
    for load, (start, end) in enumerate(places, 1):
        pages.append({"load": load, "cursor": f"after-{start}" if start else "", "body": canonical({
            "deliveries": feed[start:end], "next_cursor": f"after-{end}", "has_more": end < len(feed)}) + "\n"})
    loads, contradictions = len(pages), (
        lambda move: {"player": move["player"] % players + 1}, lambda move: {"team": "Yak"}, lambda move: {"moved_at": hour(50)})
    hours = {row["player"]: number * 96 // awards for number, row in sent if row["event_time"] == hour(number * 96 // awards)}
    for player in filter(lambda player: player % 10, range(1, players + 4)):  # Every tenth player never moves.
        # Many players move in the very moment of an award.
        moment = hours.get(player, 0) if player % 3 else chance.randint(-48, 40)
        for turn in range(chance.randint(1, 4) if player % 4 else 3):
            number = len({move["move_id"] for move in moves})
            load = min(loads, max(1, moment * loads // 96) + chance.choice((0, 0, 0, chance.randint(1, loads))))
            move = {"load": load, "move_id": f"{'Mm'[number % 2]}{number // 2:03}", "player": player,
                    # Every fourth player returns to the first team.
                    "team": chance.choice(("Fox", "Owl", "Elk")) if player % 4 else ("Fox", "Owl")[turn % 2],
                    "moved_at": hour(moment), "ingested_at": hour(load)}
            moves.append(move)
            later = {"load": min(loads, load + chance.randint(1, 9)), "ingested_at": hour(100)}
            if number % 5 == 3:
                moves.append({**move, **later, **contradictions[number // 5 % 3](move)})
            elif chance.random() < 0.2:
                moves.append({**move, **later})
            moment += chance.choice((0, chance.randint(1, 40))) if player % 4 else 20  # Some moves share a moment.
    # One player was in a team from the first moment that a version can cover. The news arrives late. Another one returns
    # to a team on the same day.
    for number, (load, player, team, moment) in enumerate(((5, 10, "Yak", "1900-01-01T00:00:00Z"), (3, 50, "Fox", hour(10)),
                                                           (3, 50, "Owl", hour(12)), (3, 50, "Fox", hour(14)))):
        moves.append({"load": load, "move_id": f"M90{number}", "player": player, "team": team, "moved_at": moment,
                      "ingested_at": hour(load)})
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
        build(min(first, loads), min(loads, first + chance.randint(0, 3)))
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
