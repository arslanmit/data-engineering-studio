#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
  '') export STUDIO_SMOKE_HOURS=1 ;;
  --two-hours) export STUDIO_SMOKE_HOURS=2 ;;
  *) echo "Usage: $0 [--two-hours]" >&2; exit 2 ;;
esac
runtime=$(mktemp -d)
printf 'Scheduler fixture and logs: %s\n' "$runtime"
api_port=$(python -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
export AIRFLOW_HOME="$runtime/airflow"
export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="sqlite:///$AIRFLOW_HOME/airflow.db"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/orchestration/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__EXECUTOR=LocalExecutor
export AIRFLOW__CORE__PARALLELISM=1
export AIRFLOW__CORE__EXECUTION_API_SERVER_URL="http://127.0.0.1:$api_port/execution/"
export AIRFLOW__API_AUTH__JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export PYTHONPATH="$PWD"
export STUDIO_SYNTHETIC_SOURCE="$runtime/events.sqlite3"
export STUDIO_BRONZE_ROOT="$runtime/bronze"
mkdir -p "$AIRFLOW_HOME"
hour=$(python - <<'PY'
import os
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from pipeline.synthetic import open_stream, produce

end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
start = end - timedelta(hours=1)
with closing(open_stream(Path(os.environ["STUDIO_SYNTHETIC_SOURCE"]))) as db:
    produce(db, 11 if os.environ["STUDIO_SMOKE_HOURS"] == "2" else 6)
    with db:
        db.execute("UPDATE events SET occurred_at=? WHERE sequence<=5", (start.isoformat(timespec="milliseconds"),))
        db.execute("UPDATE events SET occurred_at=? WHERE sequence=6", (end.isoformat(timespec="milliseconds"),))
        if os.environ["STUDIO_SMOKE_HOURS"] == "2":
            next_end = end + timedelta(hours=1)
            db.execute("UPDATE events SET occurred_at=? WHERE sequence BETWEEN 7 AND 10",
                       ((end + timedelta(minutes=59, seconds=59, milliseconds=999)).isoformat(timespec="milliseconds"),))
            db.execute("UPDATE events SET occurred_at=? WHERE sequence=11", (next_end.isoformat(timespec="milliseconds"),))
print(start.strftime("%Y-%m-%dT%H:00Z"))
PY
)
airflow db migrate >"$runtime/migrate.log" 2>&1
airflow api-server --host 127.0.0.1 --port "$api_port" >"$runtime/api.log" 2>&1 &
api=$!
airflow dag-processor >"$runtime/processor.log" 2>&1 &
processor=$!
trap 'kill "$api" "$processor" ${scheduler:-} 2>/dev/null || true' EXIT
python - <<'PYWAIT'
import os
import sqlite3
import time
from pathlib import Path

deadline = time.monotonic() + 60
with sqlite3.connect(Path(os.environ["AIRFLOW_HOME"]) / "airflow.db") as db:
    while not db.execute("SELECT 1 FROM dag WHERE dag_id = 'studio_bronze_hourly'").fetchone():
        if time.monotonic() >= deadline:
            raise TimeoutError("DAG processor did not register studio_bronze_hourly")
        time.sleep(1)
PYWAIT
airflow dags unpause studio_bronze_hourly >"$runtime/unpause.log" 2>&1
airflow scheduler >"$runtime/scheduler.log" 2>&1 &
scheduler=$!
python -m orchestration.verify_scheduled_hours "$hour" "$STUDIO_SMOKE_HOURS"
