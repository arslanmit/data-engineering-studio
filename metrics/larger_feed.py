"""Generate larger feeds with refunds, and builds that come in a wild order.

The awards and the moves are those of the warehouse stage. The same seed always gives the same rows, so the checks can work
out again what a recorded run must have read.
"""

import json
import random

from ingestion.reconcile import deliveries
from warehouse import larger_feed as warehouse
from warehouse.larger_feed import hour
from workspace_runner.manifest import canonical

# Pairs of awards, one second apart. Between them, a new day begins in UTC, or on one of the clocks of the export jobs.
BORDERS = ("2026-01-06T00:00:00Z", "2026-01-06T21:00:00Z", "2026-01-07T10:00:00Z", "2026-01-07T18:30:00Z", "2026-01-08T11:00:00Z")
EMPTY = 6  # the load of a page without awards, in every feed of the warehouse stage
BEFORE = {"00:00:00": "23:59:59", "21:00:00": "20:59:59", "10:00:00": "09:59:59", "18:30:00": "18:29:59", "11:00:00": "10:59:59"}


def border_awards(number, moment):
    """One player earns points in the last second of a day and in the first second of the next one."""
    day, time = moment[:10], moment[11:19]
    if time == "00:00:00":
        day = f"{day[:8]}{int(day[8:]) - 1:02}"
    return [{"event_id": f"B{number}{name}", "player": 700 + number, "points": 10 + number, "event_time": when,
             "schema_version": 1, "source_partition": number % 4, "ingested_at": moment}
            for name, when in (("a", f"{day}T{BEFORE[time]}Z"), ("b", moment))]


def larger_input(seed):
    """Add awards at the borders of days to the feed of the warehouse stage, and refunds of all kinds."""
    chance = random.Random(seed)
    pages, moves = warehouse.larger_input(seed)
    bodies = [json.loads(page["body"]) for page in pages]
    for number, moment in enumerate(BORDERS):
        first, second = border_awards(number, moment)
        # They arrive on different pages, and the second one comes first now and then.
        bodies[7 + 2 * number]["deliveries"].append(second)
        bodies[7 + 2 * number + chance.choice((-1, 1))]["deliveries"].append(first)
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
        if points < 2:
            continue  # Nothing can be taken back in two parts.
        part, kind = chance.randint(1, points - 1), number % 9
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
