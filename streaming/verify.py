"""Check the measured capture before publication. No synthetic fallback."""

import json
import math
import sys
from datetime import datetime
from pathlib import Path


def require(condition, label):
    if not condition:
        raise ValueError(f"Invalid streaming evidence: {label}")


def validate(data):
    require(data["source"] == "measured" and data["partitions"] == 3, "origin")
    require(datetime.fromisoformat(data["captured_at"]).utcoffset().total_seconds() == 0, "UTC")
    for name, counts in (("baseline", [600, 0, 0]), ("optimized", [200, 200, 200])):
        case = data["cases"][name]
        n = case["events"]
        require(n == 600 and case["partition_counts"] == counts, "routing")
        require(case["group_lag_after"] == case["final_stream_lag"] == case["error_rate"] == 0,
                "drain or errors")
        require(case["group_lag_before"] == n and case["peak_stream_lag"] == n - 120, "backlog")
        rate = case["throughput_eps"]
        require(math.isfinite(rate) and rate > 0, "throughput")
        recovery = case["recovery"]
        require(recovery["duplicates"] == recovery["missing"] == 0, "delivery")
        require(recovery["first_committed"] == data["cap"] == 120 and recovery["after_restart_committed"] == n, "checkpoint")
        total = 0
        for batch in case["batches"]:
            require(0 < batch["rows"] <= 120, "batch size")
            total += batch["rows"]
        require(total == n and case["batches"][-1]["remaining"] == 0, "batch reconciliation")
        for stage in ("produce_ack", "kafka_to_batch", "batch_processing", "end_to_end"):
            times = case["stages_ms"][stage]
            require(times["samples"] == (len(case["batches"]) if stage == "batch_processing" else n), "samples")
            require(0 <= times["p50"] <= times["p95"] <= times["p99"] < math.inf, stage)


if __name__ == "__main__":
    capture = json.loads(Path(sys.argv[1]).read_text())
    validate(capture)
    print("STREAM_CAPTURE=" + json.dumps(capture, separators=(",", ":"), allow_nan=False))
