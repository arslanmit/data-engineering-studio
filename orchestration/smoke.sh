#!/bin/bash
# Run the optional Airflow integration against disposable local fixtures.
set -euo pipefail

cd "$(dirname "$0")/.."
runtime=$(mktemp -d)
trap 'rm -rf "$runtime"' EXIT
export AIRFLOW_HOME="$runtime/airflow"
export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="sqlite:///$AIRFLOW_HOME/airflow.db"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/orchestration/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export PYTHONPATH="$PWD"
export STUDIO_SYNTHETIC_SOURCE="$runtime/events.sqlite3"
export STUDIO_BRONZE_ROOT="$runtime/bronze"
mkdir -p "$AIRFLOW_HOME"

python - <<'PY'
import os
from contextlib import closing
from pathlib import Path
from pipeline.synthetic import open_stream, produce

with closing(open_stream(Path(os.environ["STUDIO_SYNTHETIC_SOURCE"]))) as db:
    produce(db, 6)
    with db:
        db.execute("UPDATE events SET occurred_at='2026-01-06T11:00:00.000+00:00' WHERE sequence<=5")
        db.execute("UPDATE events SET occurred_at='2026-01-06T12:00:00.000+00:00' WHERE sequence=6")
PY
airflow db migrate >"$runtime/migrate.log" 2>&1 || { cat "$runtime/migrate.log"; exit 1; }
for expected in created unchanged; do
    airflow dags test studio_bronze_hourly '2026-01-06T12:00:00Z' >"$runtime/$expected.log" 2>&1         || { cat "$runtime/$expected.log"; exit 1; }
    grep -F "'archive_status': '$expected'" "$runtime/$expected.log"
    grep -F "state=success" "$runtime/$expected.log"
done
if airflow dags test studio_bronze_hourly '2026-01-06T11:00:00Z' >"$runtime/missing.log" 2>&1; then
    cat "$runtime/missing.log"
    exit 1
fi
grep -F "No source records found" "$runtime/missing.log"
grep -F "state=failed" "$runtime/missing.log"
test ! -e "$STUDIO_BRONZE_ROOT/date=2026-01-06/hour=10"
python - <<'PY'
import os
from pathlib import Path
from pipeline.bronze_report import report

result = report(Path(os.environ["STUDIO_BRONZE_ROOT"]), "2026-01-06T11:00Z", "2026-01-06T12:00Z")
assert (result["events"], result["players"], result["purchases"], result["revenue_cents"]) == (5, 2, 1, 499), result
print(result)
PY
