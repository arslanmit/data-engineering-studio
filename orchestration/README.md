# Optional Airflow integration

The `studio_bronze_hourly` DAG runs once per closed UTC hour using an explicit data-interval timetable. The task archives the isolated synthetic SQLite input and verifies the resulting Parquet before returning KPI metrics. A missing hour or mismatched partition fails the task. The DAG is paused when first created and catchup is disabled.

## Reproduce the isolated run

From the repository root, use a separate Python 3.12 environment.

```sh
python3.12 -m venv demo-output/airflow-venv
. demo-output/airflow-venv/bin/activate
python -m pip install -r requirements.txt -r orchestration/requirements.txt \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.1/constraints-3.12.txt
bash orchestration/smoke.sh
bash orchestration/scheduler_smoke.sh
```

The smoke script uses disposable metadata and synthetic source files. It executes three manual DagRuns, checks creation and idempotency, and checks that a missing hour fails without publishing a partition. For manual tests under this timetable, a trigger at 12:00 UTC selects the previous interval, from 11:00 to 12:00 UTC. The task uses the interval supplied by Airflow. [Airflow timetable documentation](https://airflow.apache.org/docs/apache-airflow/3.4.1/authoring-and-scheduling/timetable.html)

For a separately configured Airflow installation, set its DAG folder to `orchestration/dags` and add the repository root to `PYTHONPATH`. Supply absolute paths in `STUDIO_SYNTHETIC_SOURCE` and `STUDIO_BRONZE_ROOT` in the task environment before unpausing the DAG. Use a dedicated synthetic database and archive directory. The integration does not provision a scheduler or any cloud resources.

The Portfolio CI workflow runs both Airflow smoke scripts in a separate job on Linux. The manual runs check first-time archive creation, idempotent replay and missing-hour rejection. The job uses synthetic input and disposable metadata and checks the automatically scheduled run and the persisted DuckDB totals.

## Observed evidence

On December 16, 2026 at 06:33 UTC, Airflow 3.4.1 and Python 3.12 executed three local DagRuns against an isolated SQLite metadata database.

| Trigger (fixture UTC) | Resolved interval | Task and DagRun result |
| --- | --- | --- |
| January 6 at 12:00 | 11:00–12:00 | Success, partition created |
| January 6 at 12:00, repeated | 11:00–12:00 | Success, partition unchanged |
| January 6 at 11:00 | 10:00–11:00 | Failed, no source rows and no partition published |

The verified hour contained five events, two players, one purchase and 499 USD cents. The next-hour boundary record was excluded. An independent report reopened the persisted Parquet and returned the same totals. The Airflow timetable resolved the next scheduled interval during DAG parsing. The bounded scheduler test starts a loopback task API, a DAG processor and a scheduler with one LocalExecutor slot. It waits for automatic scheduling and independently reads the resulting Parquet with DuckDB. The script stops its Airflow processes on exit and prints the temporary directory containing test data and logs.

On December 16, 2026 at 09:59 UTC, the script exited successfully with Airflow 3.4.1 and Python 3.12. The scheduler created `scheduled__2026-12-16T09:00:00+00:00` with run type `scheduled` and state `success`. The verified 08:00–09:00 UTC partition contained five events, two players, one purchase and 499 USD cents. A sixth event at 09:00 UTC was outside the interval. This run covered one interval.

## Two consecutive scheduled intervals

Run `bash orchestration/scheduler_smoke.sh --two-hours` in the same environment. Start several minutes before the next UTC hour to allow DAG registration. The scheduler first processes the last closed interval, then waits for the next real UTC hour. Allow up to an hour plus 90 seconds for the second run. The default command still checks one closed hour.

On 2026-12-17 the isolated scheduler recorded both runs as scheduled and successful. The first started at 15:52:38 UTC and the second at 16:00:01 UTC. The verifier reopened both partitions, compared all seven columns in sequence order against SQLite and checked the report against independent SQLite aggregates.

| Interval (UTC, exclusive end) | Events | Distinct players | Purchases | Revenue (USD cents) |
| --- | ---: | ---: | ---: | ---: |
| 14:00–15:00 | 5 | 2 | 1 | 499 |
| 15:00–16:00 | 5 | 3 | 2 | 898 |
| 14:00–16:00 | 10 | 4 | 3 | 1397 |

Sequence 6 at 15:00 appeared only in the second partition. Sequences 7–10 at 15:59:59.999 were included. Sequence 11 at 16:00 was excluded. One player appeared in both hours. A longer continuous run and live integration remain open.
