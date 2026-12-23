"""Compact reward deliveries into awards. Original synthetic data only."""

import hashlib
import random
import time
from collections import defaultdict

from workspace_io import parameters, read_rows, seed, write_rows

POLICIES = {
    "event_id": lambda event: event["event_id"],
    "player_points": lambda event: (event["player"], event["points"]),
    "none": lambda event: (event["event_id"], event["ingested_at"]),
}


def content(event):
    """Ignore arrival time. A retry repeats the event but arrives later."""
    return {name: value for name, value in event.items() if name != "ingested_at"}


def compact(deliveries, policy):
    """Return awards and quarantined deliveries, independent of arrival order."""
    versions = defaultdict(list)
    for event in deliveries:
        if content(event) not in versions[event["event_id"]]:
            versions[event["event_id"]].append(content(event))
    conflicts = {event_id for event_id, seen in versions.items() if len(seen) > 1}
    key = POLICIES[policy]
    chosen = {}
    for event in sorted(deliveries, key=lambda event: (event["event_time"], event["event_id"], event["ingested_at"])):
        if event["event_id"] not in conflicts:
            chosen.setdefault(key(event), event)
    # Keep arrival order in the output. Readers must sort before comparing two runs.
    awards = [event for event in deliveries if chosen.get(key(event)) is event]
    return awards, [event for event in deliveries if event["event_id"] in conflicts]


def partition(event, count):
    """Route by a stable hash. Python's built-in string hash changes between processes."""
    return int(hashlib.sha256(event["event_id"].encode()).hexdigest()[:8], 16) % count


def slowly(rows):
    for row in rows:
        yield row
        time.sleep(parameters["row_delay_ms"] / 1000)


def main():
    deliveries = read_rows("input/deliveries.jsonl")
    random.Random(seed).shuffle(deliveries)
    awards, quarantine = compact(deliveries, parameters["dedupe_key"])
    count = parameters["partitions"]
    for index in range(count):
        part = [row for row in awards if partition(row, count) == index]
        if part:
            write_rows(f"awards/part-{index:05}.jsonl", slowly(part))
    if quarantine:
        write_rows("quarantine/part-00000.jsonl", quarantine)


if __name__ == "__main__":
    main()
