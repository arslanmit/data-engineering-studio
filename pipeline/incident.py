"""Combine workload pressure, quarantine, replay, and revenue reconciliation."""

import argparse
import json
import re

from pipeline.packets import route_packets
from pipeline.recovery import CHOICES, run_demo
from pipeline.revenue import reconcile
from pipeline.traffic import ROUTING_WEIGHTS, simulate

HOUR = "2026-01-06T11:00Z"
MANIFEST = {HOUR: {"count": 5, "sha256": "fc2508ab79bcd4bb6d1f99cb64e3fc72724cf60e0fdb28ec3cef45a1928b23e8"}}
EXPECTED_IDS = {"sale-101", "sale-102", "sale-103", "sale-104", "sale-105"}
PAYLOADS = {
    100: '{"event_id":"sale-101","cents":499}',
    250: '{"event_id":"invalid-1","cents":99',
    530: '{"event_id":"sale-102","cents":299}',
    820: '{"event_id":"sale-103","cents":499}',
    1100: '{"event_id":"invalid-2","cents":"20"}',
    1470: '{"event_id":"sale-104","cents":199}',
    1640: '{"event_id":"sale-105","cents":599}',
}
POLICIES = ("quarantine", "discard")
FIELDS = {"event_id", "cents"}


def validate_sale(event):
    if not isinstance(event, dict) or event.keys() != FIELDS:
        return "invalid_shape"
    if not isinstance(event["event_id"], str) or not re.fullmatch(r"[a-z]+-[0-9]{1,12}", event["event_id"]):
        return "invalid_event_id"
    if type(event["cents"]) is not int or not 0 <= event["cents"] <= 100_000_000:
        return "invalid_amount"
    return None


def run_incident(workers, routing, policy, restore_from):
    if policy not in POLICIES or restore_from not in CHOICES:
        raise ValueError("Unknown containment or restore option")

    # Most deliveries are load-only placeholders. The seven tracked payloads
    # enter validation only after their partition actually processes them.
    traffic = simulate(workers, routing, pause_second=4, trace_offsets=PAYLOADS)
    traced = traffic["traced_deliveries"]
    decisions = route_packets((PAYLOADS[tick["offset"]] for tick in traced), validator=validate_sale)
    accepted = []
    quarantine = []
    discarded = 0
    for tick, decision in zip(traced, decisions, strict=True):
        if decision["status"] == "accepted":
            event = decision["event"]
            accepted.append((event["event_id"], event["cents"]))
        elif policy == "quarantine":
            quarantine.append({"offset": tick["offset"], "reason": decision["reason"], "raw": decision["raw"]})
        else:
            discarded += 1

    recovered = run_demo(restore_from, stream=tuple(accepted)) if len(accepted) >= 3 else None
    target = [{"hour": HOUR, **row} for row in recovered["sales"]] if recovered else []
    report = reconcile(target, [], MANIFEST, recover=False)
    missing_ids = sorted(EXPECTED_IDS - {row["event_id"] for row in target})
    gates = {
        "capacity": traffic["passed"],
        "packet_accounting": len(accepted) + len(quarantine) == len(PAYLOADS),
        "durable_replay": recovered is not None and recovered["verified"],
        "revenue_reconciliation": report["verified"],
    }
    release = all(gates.values())
    return {
        "gates": gates,
        "release": release,
        "traffic": traffic,
        "expected_payloads": len(PAYLOADS),
        "delivered_payloads": len(traced),
        "accepted": len(accepted),
        "quarantine": quarantine,
        "discarded": discarded,
        "missing_ids": missing_ids,
        "replayed_ids": recovered["replayed_ids"] if recovered else [],
        "checkpoint_after": recovered["checkpoint_after"] if recovered else None,
        "sales": report["sales"] if release else None,
        "revenue_cents": report["revenue_cents"] if release else None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", choices=range(1, 5), type=int, default=2)
    parser.add_argument("--routing", choices=ROUTING_WEIGHTS, default="balanced")
    parser.add_argument("--policy", choices=POLICIES, default="quarantine")
    parser.add_argument("--restore", choices=CHOICES, default="committed")
    args = parser.parse_args()
    print(json.dumps(run_incident(args.workers, args.routing, args.policy, args.restore), indent=2))
