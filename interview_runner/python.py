"""Evaluate a replay exercise with the existing isolated Python script runner."""

import json
import secrets

from lakehouse.runner.server import require_local_docker
from web.script_runner import MAX_SOURCE, run_script


def grade(code):
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Enter a Python function.")

    id_prefix = secrets.token_hex(3)
    points = 2 + secrets.randbelow(500)
    first, second, third = [f"{id_prefix}-{n}" for n in range(3)]
    cases = [
        ([], []),
        ([(first, points), (first, 1), (second, points)], [(first, points), (second, points)]),
        ([(third, 0), (second, 7), (third, 4)], [(third, 0), (second, 7)]),
        ([(second, 5), (first, 6), (third, 5)], [(second, 5), (first, 6), (third, 5)]),
    ]
    marker = secrets.token_hex(16)
    program = f"""
import json
_scope = {{"__name__": "submission"}}
exec(compile({code!r}, "<submission>", "exec"), _scope)
_result = [_scope["compact"](iter(case)) for case in {[case for case, _ in cases]!r}]
print({marker!r} + json.dumps(_result))
"""
    if len(program.encode("utf-8")) > MAX_SOURCE:
        raise ValueError("Enter a Python solution of up to 6 KB.")
    require_local_docker()
    result = run_script(program)
    if result.get("error"):
        return {"passed": None, "output": result["error"]}
    if result["status"] == "timeout":
        return {"passed": False, "output": "The isolated script exceeded the execution time limit."}
    if result["status"] != "exited" or result["exit_code"] != 0:
        return {"passed": False, "output": "Check the Python syntax, function name, return value and output size."}

    lines = [line[len(marker):] for line in result["output"].splitlines() if line.startswith(marker)]
    expected = [[list(delivery) for delivery in answer] for _, answer in cases]
    try:
        passed = len(lines) == 1 and json.dumps(json.loads(lines[0])) == json.dumps(expected)
    except (ValueError, RecursionError):
        passed = False
    return {
        "passed": passed,
        "output": f"All {len(cases)} private checks passed." if passed else
        "Review retry identity, first-arrival order and support for one-pass input.",
    }
