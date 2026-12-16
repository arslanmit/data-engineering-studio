"""Compare Scala decisions against the independent Python packet validator."""

import json
import sys
from pathlib import Path

from pipeline.packets import run_fixture

decisions = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
expected = run_fixture()
if decisions != expected:
    raise SystemExit(f"Scala/Python decision mismatch\nScala: {decisions}\nPython: {expected}")
accepted = sum(row["status"] == "accepted" for row in decisions)
quarantined = len(decisions) - accepted
if (accepted, quarantined) != (2, 5):
    raise SystemExit("Unexpected fixture counts")
print(f"Scala/Python parity verified across {len(decisions)} lines: {accepted} accepted, {quarantined} quarantined")
