# Local synthetic Bronze archive verification

On December 16, 2026, a disposable producer database held five synthetic events in the 11:00 UTC hour and one at the 12:00 UTC boundary. The archive CLI wrote five rows. An independent DuckDB reopen matched their event IDs and amounts to SQLite. A second invocation returned `unchanged` and the same file digest. All 66 Python tests passed locally, including open and empty hours, source mutation, and a corrupted existing file.

```sh
python -m pipeline.bronze --source demo-output/synthetic.sqlite3 --root demo-output/bronze --hour YYYY-MM-DDTHH:00Z
```

Use a closed UTC hour that has source records. The utility snapshots the isolated SQLite source read-only, writes and verifies Parquet in staging, and publishes the partition with its manifest. The manifest records source stream identity, row count, content digest and file digest. Subsequent runs verify both source and stored contents and do not replace an existing divergent partition. An empty source hour is reported as missing evidence and does not create a partition.

This verifies the synthetic SQLite-to-Parquet path on a local filesystem. It does not exercise scheduled Airflow, production Bronze, Snowflake, dbt, or a live Kafka stream.

## Verified range KPI

On December 16 at 05:38 UTC, the two-hour synthetic fixture returned six events, two players, two purchases and 798 USD cents. Tests also withheld the report for a missing hour, a changed Parquet file, and a duplicate across two independently valid snapshots. All 70 Python tests passed.

```sh
python -m pipeline.bronze_report --root demo-output/bronze --start YYYY-MM-DDTHH:00Z --end YYYY-MM-DDTHH:00Z
```

The end hour is exclusive. DuckDB calculates the KPI only after each requested hour passes file and logical digest checks and the full range passes event and sequence uniqueness. The report covers local synthetic partitions. Live BI, warehouse parity and orchestration remain open.

## Local browser dashboard

On December 16 at 05:45 UTC, Chromium verified the dashboard at 320 and 1366 px. With the half-open interval 2026-01-06 11:00 through 13:00 UTC, it displayed six events and $7.98. Extending the end to 14:00 included a missing partition. Editing the range cleared stale totals immediately; the subsequent blocked response left all totals empty. All 70 Python tests and 12 local Studio browser tests passed.

Start with `python -m web.server --bronze-root demo-output/bronze`. The loopback dashboard is at `http://127.0.0.1:18765/bronze`. The API is disabled by default. Only an explicit local Bronze root enables reads. This does not connect the hosted portfolio to local files.

## Periodic local Bronze archive

On December 16 at 05:50 UTC, a separate process ran two sweeps one second apart over the last two closed hours. The first created two partitions. The second verified both and reported them unchanged. The current hour was skipped. Local tests also confirmed that a missing hour was reported separately and recovered when a source record became available, while a corrupted file blocked its hour without being replaced. All 72 Python tests passed.

```sh
python -m pipeline.bronze_schedule --source demo-output/synthetic.sqlite3 --root demo-output/bronze --lookback 2 --interval-seconds 300
```

The process checks immediately and then repeats until interrupted. The default invocation with no interval runs once, and `--cycles` bounds a periodic run. Each cycle reports per-hour status and an overall success flag. An incomplete bounded run exits nonzero. No operating-system service, Airflow deployment, or live integration was started.

The local dashboard reports the first failing UTC hour and a bounded reason code on a blocked range, without partial KPI results. The December 16 browser regression verified a missing 13:00 UTC partition and cleared totals.

The local dashboard lists up to 20 recent contiguous ranges that have both partition files. File presence is a selection aid. The existing report checks manifests, content and uniqueness before any KPI is shown. The December 16 test kept gaps separate, excluded partitions missing a file and selected an archived range in Chromium before verifying its 798-cent report.

### Verified CSV export

On December 16, 2026 at 07:03 UTC, Chromium downloaded `bronze-kpis.csv` for the verified two-hour sample and checked its KPI values. The API returned HTTP 409 without totals for a range containing a missing hour. Each export verifies the selected range again before writing CSV. All 73 Python tests and both Bronze browser tests passed.

On December 16, 2026, an isolated Chromium fixture changed a Parquet file after the dashboard had verified its two-hour report. The CSV request returned HTTP 409. The dashboard reported the checksum failure at 11:00 UTC and hid the previously verified totals and the export control. Both Bronze Chromium tests passed. The existing Portfolio CI browser suite discovers this regression.
