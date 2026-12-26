"""Build labeled public cases from the portfolio's synthetic pipeline."""

import json
import re
from itertools import accumulate, product

from pipeline.incident import PAYLOADS, POLICIES, run_incident
from pipeline.packets import run_fixture
from pipeline.recovery import CHOICES, run_demo as recover
from pipeline.revenue import SOURCE_FILES, run_demo as reconcile
from pipeline.sql_lab import ALTERNATE, REFERENCE, STARTER, execute
from pipeline.purchases import FIXTURE, read_deliveries
from pipeline.traffic import ARRIVALS, PARTITIONS, ROUTING_WEIGHTS, WORKER_CAPACITY, simulate


def build_sql_cases():
    queries = {
        "raw": STARTER,
        "amount": "SELECT MIN(transaction_id) AS transaction_id, cents FROM bronze GROUP BY cents ORDER BY transaction_id",
        "transaction": REFERENCE,
    }
    datasets = {"replay": list(read_deliveries(FIXTURE)), "alternate": ALTERNATE}
    return {
        name: {
            "query": query,
            "results": {key: execute(query, rows) for key, rows in datasets.items()},
        }
        for name, query in queries.items()
    }


def with_load(report):
    """Add how busy each worker is, in percent of its capacity, for the pictures of the queues."""
    edges = [0, *accumulate(ROUTING_WEIGHTS[report["routing"]])]
    before, busy = [0] * PARTITIONS, []
    for tick, arrivals in zip(report["timeline"], ARRIVALS, strict=True):
        cuts = [arrivals * edge // edges[-1] for edge in edges]
        done = [waited + end - start - left for waited, start, end, left in
                zip(before, cuts[:-1], cuts[1:], tick["partition_lag"], strict=True)]
        if sum(done) != tick["processed"] or min(done) < 0:
            raise ValueError("The load of the workers does not match the simulation")
        busy.append([round(100 * sum(done[partition] for partition in owned) / WORKER_CAPACITY)
                     for owned in report["assignments"]])
        before = tick["partition_lag"]
    return {**report, "busy": busy}


def archive_rows(archive):
    """Read the rows that a source of the revenue mission offers for the broken hour."""
    path = SOURCE_FILES[archive]
    if path is None or not path.is_file():
        return []
    return [{key: row[key] for key in ("event_id", "cents")}
            for row in map(json.loads, path.read_text(encoding="utf-8").splitlines())]


# The site shows the three cases that differ in one decision. The form of the local Studio has 48.
INCIDENTS = ((2, "balanced", "quarantine", "committed"), (2, "balanced", "discard", "committed"), (2, "balanced", "quarantine", "optimistic"))


def incident(*choice):
    """Add which packets still wait in the queue at the end, for the picture of the four checks."""
    report = run_incident(*choice)
    arrived = {tick["offset"] for tick in report["traffic"]["traced_deliveries"]}
    return {**report, "late": [re.search(r'"event_id":"([^"]+)"', raw)[1] for offset, raw in PAYLOADS.items() if offset not in arrived]}


def build_missions(every_choice=False):
    packets = run_fixture()
    incidents = product(range(1, 5), ROUTING_WEIGHTS, POLICIES, CHOICES) if every_choice else INCIDENTS
    return {
        "sql": build_sql_cases(),
        "traffic": {
            f"{workers} workers · {routing}": with_load(simulate(workers, routing))
            for workers in range(1, 5)
            for routing in ROUTING_WEIGHTS
        },
        "packets": {
            "Accepted packets": [row for row in packets if row["status"] == "accepted"],
            "Quarantined packets": [row for row in packets if row["status"] != "accepted"],
        },
        "recovery": {choice: recover(choice) for choice in CHOICES},
        "revenue": {
            f"{archive} · {action}": {**reconcile(archive, recover=action == "restore"), "archive_rows": archive_rows(archive)}
            for archive in SOURCE_FILES
            for action in ("audit", "restore")
        },
        "incident": {
            f"{workers} workers · {routing} · {policy} · {restore}": incident(workers, routing, policy, restore)
            for workers, routing, policy, restore in incidents
        },
    }
