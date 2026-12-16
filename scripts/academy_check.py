"""Record local Academy code-check results for import into the browser."""

import fcntl
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "demo-output" / "academy-checks.json"
CHECKS = {
    "scala": (("bash", "scala/check.sh"),),
    "terraform": (("bash", "infra/check.sh"),),
    "sql": (
        (sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_sql_lab.py"),
        (sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_python_lab.py"),
    ),
}


def write_report(results):
    data = {"version": 1, "checks": results}
    with TemporaryDirectory(prefix=".academy-checks-", dir=REPORT.parent) as directory:
        temporary = Path(directory) / REPORT.name
        temporary.write_text(json.dumps(data) + "\n", encoding="utf-8")
        temporary.replace(REPORT)


def run_command(command):
    try:
        return subprocess.run(command, cwd=ROOT, check=False).returncode == 0
    except OSError as error:
        print(f"Could not start {command[0]}: {error}", file=sys.stderr)
        return False


def main():
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        results = dict.fromkeys(CHECKS, False)
        # Clear old passes before running so an interrupted retry cannot leave stale results.
        write_report(results)
        for name, commands in CHECKS.items():
            print(f"Running {name} checks", flush=True)
            statuses = [run_command(command) for command in commands]
            results[name] = all(statuses)
        write_report(results)
    print(f"Academy code checks written to {REPORT.relative_to(ROOT)}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
