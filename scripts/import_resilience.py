"""Import one successful GitHub-hosted resilience run into the Pages fixtures."""

import json
import re
import subprocess
import sys
from pathlib import Path

from streaming.resilience import validate


def fetch(run_id, *args):
    return subprocess.check_output(
        ["gh", "run", "view", str(int(run_id)), *args], text=True, timeout=90
    )


def extract(log):
    if "Resilience workload removed" not in log:
        raise ValueError("Missing teardown")
    fields = {}
    for key, raw in re.findall(r"RESILIENCE_(source|captured_at|benchmark|kafka|spark|failover)=(.+)", log):
        if key in fields:
            raise ValueError(f"Ambiguous evidence for {key}")
        fields[key] = json.JSONDecoder().raw_decode(raw)[0]
    validate(fields)
    return fields


if __name__ == "__main__":
    run_id = sys.argv[1]
    meta = json.loads(fetch(run_id, "--json", "workflowName,conclusion,headSha,url"))
    if meta["workflowName"] != "Advanced resilience benchmark" or meta["conclusion"] != "success":
        raise ValueError("Expected a successful resilience workflow")
    report = extract(fetch(run_id, "--log"))
    report["provenance"] = meta
    output = Path(__file__).resolve().parents[1] / "docs/evidence/resilience.json"
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
