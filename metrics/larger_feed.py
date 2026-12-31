"""Generate larger feeds with refunds, and builds that come in a wild order.

The awards and the moves are those of the warehouse stage. The same seed always gives the same rows, so the checks can work
out again what a recorded run must have read.
"""

import json
import random
from datetime import datetime, timedelta

from ingestion.reconcile import deliveries
from warehouse import larger_feed as warehouse
from warehouse.larger_feed import hour
from workspace_runner.manifest import canonical

# Pairs of awards, one second apart, with their player and the points of each award. Between them, a new day begins in UTC, or on
# one of the clocks of the export jobs. Then come the end of a leap year, the end of a February with 29 days, and midnight in
# London in summer. In winter, the clocks of London show UTC. That summer day also lies behind the end of the older calendar.
# Player 700 earns awards for more than a year and ends below zero. Refunds take all points back from player 706. They happened
# in March 2024, and nobody delivers them before January 2026.
BORDERS = {"2026-01-06T00:00:00Z": (700, 10), "2026-01-06T21:00:00Z": (701, 11), "2026-01-07T10:00:00Z": (702, 12),
           "2026-01-07T18:30:00Z": (703, 13), "2026-01-08T11:00:00Z": (704, 14), "2025-01-01T00:00:00Z": (700, -15),
           "2024-03-01T00:00:00Z": (706, 16), "2026-07-08T23:00:00Z": (707, 17)}
NOTHING_LEFT = ("B6a", "B6b")
EMPTY = 6  # the load of a page without awards, in every feed of the warehouse stage


def border_awards(number, moment, player, points):
    """One player earns points in the last second of a day and in the first second of the next one."""
    before = datetime.fromisoformat(moment) - timedelta(seconds=1)
    return [{"event_id": f"B{number}{name}", "player": player, "points": points, "event_time": when,
             "schema_version": 1, "source_partition": number % 4, "ingested_at": moment}
            for name, when in (("a", f"{before:%Y-%m-%dT%H:%M:%SZ}"), ("b", moment))]


def larger_input(seed):
    """Add awards at the borders of days to the feed of the warehouse stage, and refunds of all kinds."""
    chance = random.Random(seed)
    pages, moves = warehouse.larger_input(seed)
    bodies = [json.loads(page["body"]) for page in pages]
    for number, (moment, (player, points)) in enumerate(BORDERS.items()):
        first, second = border_awards(number, moment, player, points)
        # They arrive on different pages, and the second one comes first now and then. Every feed has more than 20 pages.
        page = 7 + 2 * number if number < 7 else 2
        bodies[page]["deliveries"].append(second)
        bodies[page + chance.choice((-1, 1))]["deliveries"].append(first)
    pages = [{**page, "body": canonical(body) + "\n"} for page, body in zip(pages, bodies)]
    return pages, moves, larger_refunds(chance, pages)


def larger_refunds(chance, pages):
    """Take back points of many awards. Whatever arrives, the refunds of one award never exceed its points."""
    awards, loads, refunds = {}, len(pages), []
    for page in pages:
        for row in deliveries([page]):
            awards.setdefault(row["event_id"], (page["load"], row))

    def send(load, name, event_id, points, moment, second=0):
        load = min(max(load, 1), loads)
        refunds.append({"load": load, "refund_id": name, "event_id": event_id, "points": points,
                        "refunded_at": f"{hour(moment)[:-3]}{second:02}Z", "ingested_at": hour(4 * load)})

    for number, (event_id, (load, award)) in enumerate(awards.items()):
        # Neighbours differ only in the case of a letter.
        name, points, late, moment = f"{'Rr'[number % 2]}{number // 2:03}", award["points"], chance.randint(1, 15), 4 * load + 1
        if event_id in NOTHING_LEFT:
            moment = -674 * 24  # hours before the feed begins
        if points < 2:
            continue  # Nothing can be taken back in two parts.
        part, kind = chance.randint(1, points - 1), 1 if event_id in NOTHING_LEFT else number % 9
        if kind == 0:
            send(load, name, event_id, points, moment)  # all of it, together with the award
        elif kind == 1:
            send(load + late, name, event_id, points, moment)  # all of it, much later
        elif kind == 2:
            send(load + late, name, event_id, part, moment)
        elif kind == 3:  # two parts that look alike
            for place, lag in (("x", late), ("y", chance.choice((late, late + 2)))):
                send(load + lag, name + place, event_id, points // 2, moment)
        elif kind == 4:
            send(load - late, name, event_id, part, moment)  # The refund is here before its award.
        elif kind == 5:  # sent again
            send(load + late, name, event_id, part, moment)
            send(load + late + chance.randint(0, 3), name, event_id, part, moment)
        elif kind == 6:  # contradicts itself later: in the points, in the award, or by one second
            send(load + 1, name, event_id, part, moment)
            other = ((event_id, points, moment), ("A900", part, moment), (event_id, part, moment, 1))[number // 9 % 3]
            send(load + 1 + late, name, *other)
    # Cases that chance may not bring: a refund whose award never arrives, one that contradicts itself in one load, and
    # one of an award that contradicts itself on one page.
    send(EMPTY, "R900", "A901", 5, 3)
    send(5, "R901", "B0a", 1, 9)
    send(5, "R901", "B0a", 2, 9)
    send(2, "R902", "E900", 5, 4)
    return sorted(refunds, key=lambda refund: refund["load"])


def larger_history(seed, loads):
    """Read the loads in a wild order. Every kind of build changes days that earlier reports have shown."""
    chance = random.Random(seed)
    first, second = chance.randint(3, 6), chance.randint(9, 12)
    middle, again = chance.randint(second + 2, loads - 4), chance.randint(1, first)
    builds = [
        (EMPTY, EMPTY),  # finds refunds and no award, so there are no cohorts yet
        (1, first),
        (first + 3, second),  # skips two loads
        (first, first + 3),  # comes back for them, and reads two others a second time
        (second + 1, middle),
        (again, again + 4),  # reads again what it has long read
        (1, middle - 1, True),  # starts again in an empty warehouse, and leaves out the newest load
        (loads - 1, loads),  # the end comes before the rest
        (middle, loads - 2),
    ]
    return [{"first_load": first, "last_load": last, **({"full_refresh": True} if full else {})}
            for first, last, *full in builds]
