# Failure Recovery & Data Reliability Lab

## Interview walkthrough

Start with a release decision. Can a dashboard publish a two-hour KPI when one of its inputs changes after the hour closes?

| Fault | Why stop publication? | Expected count after repair |
| --- | --- | ---: |
| Late event | The stored snapshot can still pass its checksum while disagreeing with the source. Compare the hour with the source before release. | 7 |
| Missing partition | Aggregating only the surviving files would undercount events. Require contiguous coverage. | 6 |
| Damaged Parquet | The file bytes disagree with the manifest. Block the report before consuming the data. | 6 |

The baseline contains six synthetic events. Only the late arrival changes the source. Rebuilding an hour from its original records is a backfill. Repeating that backfill without changing the result demonstrates idempotency. A retry alone cannot establish that the first result was correct.

## Reproduce

From the repository root with CI dependencies and Chromium installed, run these checks.

```sh
python -m unittest discover -s tests -p 'test_reliability*.py' -v
python -m unittest discover -s tests -p browser_smoke.py -k reliability -v
python -m unittest discover -s tests -p site_smoke.py -k reliability -v
```

The local page executes the pipeline on demand. The static page replays results produced by the site build. The build rejects any scenario without evidence of a blocked release, recovery and an idempotent retry.

The lab uses the local Bronze worker with a controlled clock. It does not schedule an Airflow run or repair a live archive. The [scheduler checks](../../orchestration/README.md) cover a separate execution path.

## Verification on 2026-12-19 UTC

The isolated fixture covers 2026-01-06 11:00–13:00 UTC, excluding the end. The late event at 11:59:59.999 raised the event count to seven and distinct players to three. Missing and damaged partitions each recovered six events and two players. All three runs matched two purchases and 798 USD cents. The healthy 12:00 partition retained its file hashes and modification times. Both partitions remained unchanged after a second pass.

Local verification passed 5 engine tests, the build rejection test, 16 Studio browser tests and 3 static site browser tests. The full Python discovery run passed 87 tests and skipped 3 opt-in Docker checks. Chromium also verified that a failed request hides the previous successful report.
