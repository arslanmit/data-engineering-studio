"""Measure a disposable SQLite stream and replay two modeled incidents."""

import json
import sqlite3
import time
from collections import deque
from contextlib import closing
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.synthetic import consume, open_stream, produce, status

EVENTS = 48
THRESHOLDS = {
    "freshness_s": 2,
    "lag": 5,
    "p95_ms": 500,
    "sla_freshness_s": 4,
    "sla_percent": 99,
    "slo_percent": 95,
}
INCIDENTS = {
    "slow_consumer": {
        "title": "Consumer slowdown and recovery",
        "root_cause": (
            "Input rate stayed flat while consumer capacity fell. The queue grew "
            "and older events took longer to reach the consumer. Restored capacity "
            "above the input rate cleared the backlog."
        ),
        "arrivals": (6, 6, 6, 6, 6, 6, 6, 6),
        "capacity": (6, 6, 2, 2, 2, 12, 12, 6),
        "stages": (
            "Baseline", "Baseline", "Consumer slows", "Queue grows", "Queue grows",
            "Capacity restored", "Backlog cleared", "Recovered",
        ),
    },
    "stale_source": {
        "title": "Upstream delivery stalls",
        "root_cause": (
            "The source stopped producing events while consumer capacity stayed "
            "available. Lag remained at zero even as published data grew stale. "
            "Delivery resumed after the source recovered."
        ),
        "arrivals": (6, 6, 0, 0, 0, 0, 0, 6),
        "capacity": (6,) * 8,
        "stages": (
            "Baseline", "Baseline", "Source pauses", "Freshness warning",
            "Source still paused", "Freshness breach", "Source still paused", "Delivery resumes",
        ),
    },
}


def latency_percentiles(samples_ms):
    """Report nearest-rank percentiles and represent empty samples as missing."""
    ordered = sorted(samples_ms)
    return {
        f"p{percent}": round(ordered[ceil(percent / 100 * len(ordered)) - 1], 3) if ordered else None
        for percent in (50, 95, 99)
    }


def alerts_for(freshness_s, lag, p95_ms, thresholds):
    alerts = []
    if freshness_s is None or freshness_s > thresholds["freshness_s"]:
        alerts.append("Data freshness exceeded the SLO")
    if lag > thresholds["lag"]:
        alerts.append("Consumer lag exceeded the SLO")
    if p95_ms is not None and p95_ms > thresholds["p95_ms"]:
        alerts.append("P95 latency exceeded the SLO")
    return alerts


def health_for(freshness_s, alerts, thresholds):
    if freshness_s is None or freshness_s > thresholds["sla_freshness_s"]:
        return "critical"
    return "degraded" if alerts else "healthy"


def measure():
    """Run a single producer burst and a real checkpointed SQLite drain."""
    enqueued_at = {}
    latencies = []
    queue_latencies = []
    processing_latencies = []
    failures = 0
    with TemporaryDirectory(prefix="studio-operations-") as directory:
        with closing(open_stream(Path(directory) / "events.sqlite3")) as db:
            for _ in range(EVENTS):
                # Start at the producer transaction call to include producer commit.
                requested_at = time.perf_counter_ns()
                event = produce(db, 1)
                enqueued_at[event["last_sequence"]] = requested_at

            queued = status(db)
            peak_lag = queued["lag"]
            drain_started = time.perf_counter_ns()
            for _ in range(peak_lag):
                consume_started = time.perf_counter_ns()
                try:
                    batch = consume(db, 1)
                except sqlite3.Error:
                    failures += 1
                    continue
                committed_at = time.perf_counter_ns()
                if batch["processed"] != 1:
                    failures += 1
                    continue
                enqueue_started = enqueued_at[batch["last_sequence"]]
                latencies.append((committed_at - enqueue_started) / 1_000_000)
                queue_latencies.append((consume_started - enqueue_started) / 1_000_000)
                processing_latencies.append((committed_at - consume_started) / 1_000_000)
            elapsed_s = (time.perf_counter_ns() - drain_started) / 1_000_000_000

            finished = status(db)
            successful = peak_lag - failures
            if (finished["processed"], finished["last_sequence"], finished["lag"]) != (
                    successful, successful, failures):
                raise RuntimeError("Observed SQLite checkpoint does not reconcile with measured commits")

            latest_committed, = db.execute(
                "SELECT MAX(occurred_at) FROM events WHERE sequence <= ?",
                (finished["last_sequence"],),
            ).fetchone()
            captured_at = datetime.now(timezone.utc)
            freshness_s = (
                max(0.0, (captured_at - datetime.fromisoformat(latest_committed)).total_seconds())
                if latest_committed is not None else None
            )
            latency_ms = latency_percentiles(latencies)
            alerts = alerts_for(freshness_s, finished["lag"], latency_ms["p95"], THRESHOLDS)
            if failures:
                alerts.append("One or more consumer commits failed")

    return {
        "source": "measured",
        "captured_at": captured_at.isoformat(),
        "events": finished["processed"],
        "elapsed_s": elapsed_s,
        "attempts": peak_lag,
        "samples": len(latencies),
        "error_rate": failures / peak_lag,
        "health": "critical" if failures else health_for(freshness_s, alerts, THRESHOLDS),
        "freshness_s": freshness_s,
        "lag": finished["lag"],
        "peak_lag": peak_lag,
        "throughput_eps": round(finished["processed"] / elapsed_s, 2),
        "latency_ms": latency_ms,
        "stages_ms": {
            "queue": latency_percentiles(queue_latencies),
            "processing": latency_percentiles(processing_latencies),
        },
        "alerts": alerts,
    }


def attainment(good, eligible, target):
    percent = 100 * good / eligible
    return {
        "eligible": eligible,
        "good": good,
        "percent": round(percent, 2),
        "target": target,
        "met": percent >= target,
    }


def simulate(incident, thresholds):
    """Model a FIFO queue in one-second windows with virtual processing time."""
    backlog = deque()
    timeline = []
    latest_committed = None
    for second, (arrivals, capacity, stage) in enumerate(
        zip(incident["arrivals"], incident["capacity"], incident["stages"], strict=True)
    ):
        window_start_ms = 1_000 * second
        backlog.extend([window_start_ms] * arrivals)
        samples = []
        processed = min(len(backlog), capacity)
        for index in range(processed):
            latest_committed = backlog.popleft()
            completion_ms = window_start_ms + (index + 1) * 10
            samples.append(completion_ms - latest_committed)

        freshness_s = (window_start_ms + 1_000 - latest_committed) / 1_000
        latency_ms = latency_percentiles(samples)
        alerts = alerts_for(freshness_s, len(backlog), latency_ms["p95"], thresholds)
        timeline.append({
            "second": second,
            "stage": stage,
            "health": health_for(freshness_s, alerts, thresholds),
            "freshness_s": freshness_s,
            "lag": len(backlog),
            "throughput_eps": processed,
            "arrivals": arrivals,
            "capacity": capacity,
            "latency_ms": latency_ms,
            "alerts": alerts,
        })

    slo_good = sum(not window["alerts"] for window in timeline)
    sla_good = sum(window["freshness_s"] <= thresholds["sla_freshness_s"] for window in timeline)
    return {
        "source": "simulation",
        "title": incident["title"],
        "root_cause": incident["root_cause"],
        "timeline": timeline,
        "slo": attainment(slo_good, len(timeline), thresholds["slo_percent"]),
        "sla": attainment(sla_good, len(timeline), thresholds["sla_percent"]),
    }


def simulations():
    return {
        "thresholds": dict(THRESHOLDS),
        "simulations": {name: simulate(incident, THRESHOLDS) for name, incident in INCIDENTS.items()},
    }


def run():
    return {"measured": measure(), **simulations()}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
