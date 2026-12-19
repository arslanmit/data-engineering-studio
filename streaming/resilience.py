"""Assemble measured evidence only after all independent checks pass."""

import json
import math
import sys
from pathlib import Path

from streaming.verify import require, validate as validate_benchmark


def validate(data):
    require(data["source"] == "measured", "source")
    bench = data["benchmark"]
    trials = bench["trials"]
    require(data["captured_at"] == bench["captured_at"] and bench["warmups"] == 2, "warmup")
    require([t["route"] for t in trials] == ["baseline", "optimized", "optimized", "baseline"], "order")
    for pair in (trials[:2], trials[2:]):
        validate_benchmark({**bench, "cases": {t["route"]: t for t in pair}})
        for trial in pair:
            require(trial["restart_seconds"] > 0 and math.isclose(
                trial["restart_seconds"] * trial["throughput_eps"], 480, rel_tol=1e-6), "rate")
    kafka = data["kafka"]
    group = kafka["rebalance"]
    require(group["member_counts"] == [1, 2, 1] and
            [sorted(p) for p in group["partition_counts"]] == [[3], [1, 2], [3]], "assignment")
    require(group["events"] == 18 and group["missing"] == group["duplicates"] == group["group_lag_after"] == 0, "group delivery")
    producer = kafka["idempotence"]
    require(producer["enabled"] is True and producer["acks"] == "all" and
            producer["broker_last_sequence"] == 3 and producer["physical_records"] == 4 and producer["unique_event_ids"] == 3 and
            producer["application_duplicates"] == 1, "idempotence")
    schema = kafka["schema"]
    require(schema["accepted_v1"] == schema["accepted_v2"] == 1 and
            schema["dlq_records"] == 2 and schema["dlq_reasons"] == ["unsupported_version", "invalid_amount"], "schema")
    spark = data["spark"]
    crash = spark["crash"]
    require(spark["source"] == "measured" and crash["signal"] == "SIGKILL" and crash["exit_code"] == 137
            and crash["same_query_id"] is True and crash["changed_run_id"] is True, "forced restart")
    require(crash["first_committed"] == 6 and crash["after_restart_committed"] == 12
            and crash["duplicate_ids"] == crash["missing_ids"] == 0
            and 0 < crash["recovery_ms"] < math.inf, "reconciliation")
    clock = spark["watermark"]
    require(clock["delay_seconds"] == 10 and clock["accepted_late"] == clock["dropped_late"] == 1 and
            clock["rejected_late_count"] >= 1 and clock["finalized_event_count"] == 2, "watermark")
    fail = data["failover"]
    require(fail["replicas"] == 3 and fail["verified_messages"] == 2 and
            fail["leader_before"] in (1, 2, 3) and fail["leader_after"] in (1, 2, 3)
            and fail["leader_before"] != fail["leader_after"], "leader election")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    benchmark, kafka, spark = (json.loads((root / f"{key}.json").read_text())
                               for key in ("bench", "kafka", "spark"))
    report = dict(source="measured", captured_at=benchmark["captured_at"], benchmark=benchmark,
                  kafka=kafka, spark=spark, failover=dict(leader_before=int(sys.argv[2]),
                  leader_after=int(sys.argv[3]), replicas=3, verified_messages=2))
    validate(report)
    for key, value in report.items():
        print("RESILIENCE_" + key + "=" + json.dumps(value, separators=(",", ":"), allow_nan=False))
