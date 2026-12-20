"""Local practice evaluator. Fixtures stay out of the static site."""
import json
import secrets
import subprocess
import sys
from pathlib import Path


def grade(code, task="sum"):
    if task not in ("sum", "count"):
        raise ValueError("Unknown question.")
    if not isinstance(code, str) or not 0 < len(code) <= 8192:
        raise ValueError("Enter a SQL query of up to 8192 characters.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).resolve()), task],
            input=code, capture_output=True, text=True, timeout=8,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Evaluation timed out.") from None
    if result.returncode:
        raise ValueError("Use one valid SELECT on events(player, points).")
    passed = json.loads(result.stdout)
    return {"passed": passed, "output": "All three private checks passed." if passed
            else "Check duplicates, non-positive values, aliases and ascending order."}


def check(sql, task):
    import duckdb

    n = 1 + secrets.randbelow(1000)
    cases = [[(5, n), (2, 0), (5, n), (1, 3), (1, -4)],
             [(1, -3), (2, None)], [(3, 4), (4, n), (3, n), (2, None)]]
    for rows in cases:
        with duckdb.connect(config={"enable_external_access": False, "threads": 1,
                                    "memory_limit": "96MB", "max_temp_directory_size": "0B"}) as db:
            db.execute("SET lock_configuration=true")
            db.execute("CREATE TABLE events(player INTEGER, points INTEGER)")
            db.executemany("INSERT INTO events VALUES (?,?)", rows)
            statements = db.extract_statements(sql)
            if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
                raise ValueError()
            result = db.execute(statements[0])
            if [c[0] for c in result.description] != ["player", "total" if task == "sum" else "awards"]:
                return False
            expected = {}
            for player, points in rows:
                if points and points > 0:
                    expected[player] = expected.get(player, 0) + (points if task == 'sum' else 1)
            if result.fetchmany(len(expected) + 1) != sorted(expected.items()):
                return False
    return True


if __name__ == "__main__":
    print(json.dumps(check(sys.stdin.read(), sys.argv[1])))
