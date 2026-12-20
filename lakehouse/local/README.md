# Local Spark and Delta verification

This lab runs Apache Spark Structured Streaming and Delta Lake on one machine with two local Spark threads. It uses synthetic game events, loopback networking and disposable directories. The browser's Lakehouse timeline is a simulation. Databricks Auto Loader, Unity Catalog and Lakeflow Jobs require their own workspace validation.

## Run

Use Java 17 and Python 3.12. The first run fetches pinned Python packages and the matching Delta Lake jars from Maven. Allow a few minutes and at least 2 GB of free disk for dependency installation and the JVM.

```bash
python3.12 -m venv /tmp/studio-delta-venv
/tmp/studio-delta-venv/bin/python -m pip install -r lakehouse/local/requirements.txt
/tmp/studio-delta-venv/bin/python lakehouse/local/verify_delta.py
```

The traceback containing `simulated stop after Silver MERGE, before the batch commits` is intentional. The process must exit zero and print a JSON record with `"execution": "local_spark_delta"`. Any other streaming exception is a failure. The script removes its run directory and stops its Spark session on exit.

| Stage | What the script checks |
| --- | --- |
| Bronze | Six events across two file arrivals. Restarting the same Delta sink with its checkpoint and no new files leaves the row count unchanged. |
| Silver | Invalid negative points stay in Bronze. Each batch chooses the latest revision per event ID and merges only newer revisions. |
| Failure and recovery | An exception occurs after the Silver MERGE commits. Restarting the stream retries that batch ID. The existing revisions make replay harmless. A reused StreamingQuery ID checks checkpoint continuity. |
| Time Travel | The pre-recovery Silver version still returns the original two events and values. |
| Schema evolution | An explicit merge-schema write adds the nullable `country` field. Earlier rows read a null value. |
| Gold | Spark SQL aggregates the evolved Silver table and writes the resulting player totals to Delta. |

The exercise models one payload per event ID and revision. A production contract would also quarantine conflicting payloads for the same revision and capture quality counts as durable metrics. The injected failure tests a streaming query restart within the same Spark session, with state read from disk.

See the [Delta Lake release compatibility matrix](https://docs.delta.io/releases/) and [Apache Spark AvailableNow trigger contract](https://spark.apache.org/docs/4.0.0/api/scala/org/apache/spark/sql/connector/read/streaming/SupportsTriggerAvailableNow.html).
