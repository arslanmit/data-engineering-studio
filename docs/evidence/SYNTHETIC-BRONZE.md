# Local synthetic Bronze archive verification

On December 16, 2026, a disposable producer database held five synthetic events in the 11:00 UTC hour and one at the 12:00 UTC boundary. The archive CLI wrote five rows. An independent DuckDB reopen matched their event IDs and amounts to SQLite. A second invocation returned `unchanged` and the same file digest. All 66 Python tests passed locally, including open and empty hours, source mutation, and a corrupted existing file.

```sh
python -m pipeline.bronze --source demo-output/synthetic.sqlite3 --root demo-output/bronze --hour YYYY-MM-DDTHH:00Z
```

Use a closed UTC hour that has source records. The utility snapshots the isolated SQLite source read-only, writes and verifies Parquet in staging, and publishes the partition with its manifest. The manifest records source stream identity, row count, content digest and file digest. Subsequent runs verify both source and stored contents and do not replace an existing divergent partition. An empty source hour is reported as missing evidence and does not create a partition.

This verifies the synthetic SQLite-to-Parquet path on a local filesystem. It does not exercise scheduled Airflow, production Bronze, Snowflake, dbt, or a live Kafka stream.
