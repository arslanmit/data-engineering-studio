# Fault-Tolerant Ingestion · S2

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/ingestion.html) · [Recorded JSON](ingestion.json) · [Design and guarantee](../../ingestion/README.md)

Status: in review. The owner has run the check. The stage reviewer has not repeated it yet.

## Acceptance check

```sh
.venv/bin/python -m ingestion.acceptance
```

[Install the requirements and pull the pinned image](../../ingestion/README.md#run-it) first. The command performs 85 runs in real containers with original synthetic data and a temporary directory. It took 38 to 56 seconds here. The runs used the pinned Python 3.12 image on a local arm64 Docker engine with 96 MB of memory and half a CPU per run. The crash maps used two CPUs.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| All three faults in one run | The service refuses the first request with HTTP 429 and sends one page twice. The supervisor kills the worker with `SIGKILL` between the last page and its cursor | Events A, B and C once each: 3 awards, 2 players and 25 points. Saving the cursor after the data and saving both in one transaction gave the same result |
| HTTP 429 | Compare the refusal with the next request on the clock of the service, in 37 runs | The worker came back after 1.02 to 1.03 seconds when it was asked to wait one, and after 2.03 seconds when it was asked to wait two |
| Repeated page | Compare the SHA-256 of every body that the service sent with every page that the database kept | One page arrived for two places in the feed. It was kept twice and counted once |
| Crash before the cursor update | Read the exit status, the last statement that SQLite announced and a copy of the database | The worker died from signal 9 before `INSERT INTO saved_cursor`. Its successor asked for the last page again |
| Crash before any statement | Kill a new worker before its first SQL statement, another one before its second, and so on. Then let a successor finish. 504 kills in three designs | With the event ID, both safe designs always ended with A, B and C. Saving the cursor first lost an event after 33 of 94 kills |
| Unsafe designs | Run all 72 combinations of faults, cursor order and key. Compare each result with a prediction on paper | 20 were right and 52 were wrong, each in the predicted way |
| Next sync | One delivery appears after the first sync | The second sync asked only for that delivery |
| Kept input | DuckDB on the host runs the same `increment.sql` over the kept pages of each run | The same sorted digest for all 72 combinations |
| Larger feed | Six runs with up to 361 deliveries of 300 events, 12 of them with contradictory versions. The service answers 429 and 503, cuts answers off, sends the previous or an older page and stays down for six requests. In four runs, ten workers die at random moments | 288 awards and 24 quarantined versions, equal to a full pass over the feed. No commit wrote more than 62 rows |
| Failed sync | The service stays down behind the first page | The sync gave up after six tries, and the run failed. Readers still saw the last complete snapshot |

The checks do not trust what the worker logs about itself. [How the check judges](../../ingestion/README.md#how-the-check-judges) lists the other witnesses.

### Measured recovery

These times come from the recorded run with all three faults and the cursor after the data. They count from the start of the supervisor.

| Moment | Seconds |
| --- | --- |
| First failure, the kill | 1.049 |
| Detection, the supervisor reads the exit status | 1.050 |
| Restart of the next worker | 1.052 |
| Recovery, that worker has reached the end of the feed | 1.059 |

The host confirmed the published result 1.94 seconds after the run had started. In all 36 combinations with a crash, a successor had finished 8 to 60 milliseconds after the kill. The feed holds four deliveries, so these times say nothing about a larger one.

## Review outcome

AI reviewers read the change and reproduced each defect before reporting it. They do not replace the stage reviewer.

| Pass | Scope | Result |
| --- | --- | --- |
| 1 | First program and check, four reviewers | 13 of 19 deliberately broken programs passed the check, because it believed the worker's own log. The check now uses other witnesses |
| 2 | Whole change, four reviewers | 20 more broken programs passed, for example one that commits without a journal and one that forgets an event after six pages. Now 15 of them fail the check and 5 fail a unit test. The page also showed a wrong merge as correct if its totals were right |

The second pass stopped early at a usage limit, so only its finished experiments count. They found no wrong result of the safe designs in 85 larger runs with 828 kills, in 12,668 random histories with 8,597 kills, or after cutting each HTTP answer at each byte.

`tests/test_ingestion_checks.py` repeats 43 broken programs without Docker, and the matching check must notice each of them.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S2. Owner: Claude (AI agent). Reviewer: Codex (AI agent) |
| Branch and base revision | `claude/data-engineering-studio-review-15571f`, based on `f2bfa9f` |
| New files | `ingestion/`, `site/ingestion*`, `tests/test_ingestion_*`, `tests/ingestion_*.py`, `docs/evidence/ingestion.json` and this record |
| Changed files | `workspace_runner/lab.py`, `lakehouse/runner/server.py`, `scripts/build_site.py`, `scripts/analytics_assets.py`, `browser_sql/build.mjs`, `site/duck-engine.js`, `site/index.html`, `site/workspace.html`, three existing test files, `.github/workflows/ci.yml`, both README files, the build plan and the S1 record with its evidence |
| Interfaces affected | The local runner gains `/api/ingestion` routes. `/api/workspace` keeps its requests and answers. Another exercise can now extend `workspace_runner.lab.Lab`. The SQL pages in the browser use the `eh` build of DuckDB, because the older one hides SQL errors. It needs WebAssembly exceptions, which the major browsers have supported since 2022 |
| Reproduction | The command above. [Setup and environment](../../ingestion/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](ingestion.json) hold the code, input and output digests |
| Rollback | Revert the merge. It also brings back the earlier S1 evidence. The older runner ignores `.workspaces/projects/rewards-ingestion/`, so delete that folder only if you no longer need it |
| Next action | S3 can model `awards`, `quarantine` and `player_totals`. Its full refresh reads all of `raw_pages`, and its backfill replays a range of them in the order of `load` |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m ingestion.acceptance`, from a clean clone with a new environment | 10 of 10 passed, 84 runs recorded |
| `python -m workspace_runner.acceptance`, from the same clone | 9 of 9 passed, 24 choices recorded |
| `STUDIO_TEST_DOCKER=1 python -m unittest discover -s tests` | 253 passed |
| `site_smoke.py`, the public pages in Chromium | 23 passed |
| `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 7 and 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 21, 13 and 1 passed |
| `node --test` for page logic and planning formulas | 30 passed |

## Open gaps

- Every run starts with an empty database in the memory of its container. A later run does not continue from an earlier snapshot.
- Power loss, a lost container and a full disk are untested. The checks kill processes.
- The database is SQLite. Other databases commit in the same order but have not been tested.
- The service is synthetic and speaks plain HTTP on the loopback address. Real sources, TLS, authentication and parallel partitions are not covered.
- An event that appears behind a saved cursor is never read. [What the guarantee needs](../../ingestion/README.md#what-the-guarantee-needs) lists every assumption.
- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- The recorded manifests name the commit that holds the code. The evidence itself was added in the next commit.
