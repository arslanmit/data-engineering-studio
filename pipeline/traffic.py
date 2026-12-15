"""Deterministic consumer lag model for the fictional Traffic Storm mission."""

import argparse
import json
from collections import deque
from itertools import accumulate

PARTITIONS = 4
WORKER_CAPACITY = 90
ARRIVALS = (240,) * 6 + (40,) * 6
DEADLINE = 10
BUDGET = 36
ROUTING_WEIGHTS = {"balanced": (1, 1, 1, 1), "skewed": (9, 1, 1, 1)}


def simulate(workers, routing, *, pause_second=None, trace_offsets=()):
    """Assign each partition to exactly one consumer and process a fixed trace."""
    if type(workers) is not int or not 1 <= workers <= PARTITIONS:
        raise ValueError("Choose one to four consumers")
    if routing not in ROUTING_WEIGHTS:
        raise ValueError("Unknown partition routing")

    if pause_second is not None and not 1 <= pause_second <= len(ARRIVALS):
        raise ValueError("Invalid paused second")
    tracked = set(trace_offsets)
    if any(type(offset) is not int or not 1 <= offset <= sum(ARRIVALS) for offset in tracked):
        raise ValueError("Invalid traced delivery")
    trace = []
    pending_offsets = [deque() for _ in range(PARTITIONS)]
    source_offset = 0
    weights = ROUTING_WEIGHTS[routing]
    weight_boundaries = [0, *accumulate(weights)]
    assignments = [list(range(worker, PARTITIONS, workers)) for worker in range(workers)]
    lag = [0] * PARTITIONS
    timeline = []
    # Rotate service within a worker so a busy partition cannot always go first.
    next_slot = [0] * workers
    for second, arrivals in enumerate(ARRIVALS, start=1):
        offsets = [arrivals * weight // weight_boundaries[-1] for weight in weight_boundaries]
        incoming = [end - start for start, end in zip(offsets, offsets[1:])]
        lag = [pending + added for pending, added in zip(lag, incoming, strict=True)]
        if tracked:
            for partition, count in enumerate(incoming):
                pending_offsets[partition].extend(range(source_offset + 1, source_offset + count + 1))
                source_offset += count
        processed = 0
        capacity = 0 if second == pause_second else WORKER_CAPACITY
        for worker, partitions in enumerate(assignments):
            for _ in range(capacity):
                for offset in range(len(partitions)):
                    slot = (next_slot[worker] + offset) % len(partitions)
                    partition = partitions[slot]
                    if lag[partition]:
                        lag[partition] -= 1
                        processed += 1
                        if tracked:
                            delivered = pending_offsets[partition].popleft()
                            if delivered in tracked:
                                trace.append({"offset": delivered, "second": second, "partition": partition})
                        next_slot[worker] = (slot + 1) % len(partitions)
                        break
                else:
                    break
        timeline.append({
            "second": second,
            "arrivals": arrivals,
            "processed": processed,
            "lag": sum(lag),
            "partition_lag": lag.copy(),
        })

    produced = sum(ARRIVALS)
    processed = sum(tick["processed"] for tick in timeline)
    final_lag = timeline[-1]["lag"]
    drain = next((tick["second"] for tick in timeline[6:] if tick["lag"] == 0), None)
    cost = workers * len(ARRIVALS)
    unaccounted = produced - processed - final_lag
    return {
        "mode": "simulation",
        "traced_deliveries": trace,
        "workers": workers,
        "routing": routing,
        "assignments": assignments,
        "timeline": timeline,
        "records_arrived": produced,
        "records_processed": processed,
        "unaccounted_records": unaccounted,
        "peak_lag": max(tick["lag"] for tick in timeline),
        "final_lag": final_lag,
        "drain_second": drain,
        "cost_units": cost,
        "met_deadline": drain is not None and drain <= DEADLINE,
        "within_budget": cost <= BUDGET,
        "passed": drain is not None and drain <= DEADLINE and cost <= BUDGET and unaccounted == 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, PARTITIONS + 1), default=2)
    parser.add_argument("--routing", choices=ROUTING_WEIGHTS, default="balanced")
    args = parser.parse_args()
    print(json.dumps(simulate(args.workers, args.routing), indent=2))
