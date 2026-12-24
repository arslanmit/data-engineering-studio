# Fault-Tolerant Ingestion · S2

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/ingestion.html) · [Recorded JSON](ingestion.json) · [Design and guarantee](../../ingestion/README.md)

Status: passed on 2026-12-23 (UTC). The stage reviewer, Codex, reproduced the acceptance check and passed `40b3793`. Another reviewer passed the final code at `8d7f2c6`, because Codex had reached its usage limit. Codex also passed a [later change of one rule](#change-after-s3). The check also passes on GitHub Actions.

## Acceptance check

```sh
.venv/bin/python -m ingestion.acceptance
```

[Install the requirements and pull the pinned image](../../ingestion/README.md#run-it) first. The command performs 96 runs in real containers with original synthetic data and a temporary directory. It took 43 seconds here. The runs used the pinned Python 3.12 image on a local arm64 Docker engine with 96 MB of memory and half a CPU per run. The crash maps used two CPUs.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| All three faults in one run | The service refuses the first request with HTTP 429 and sends one page twice. The supervisor kills the worker with `SIGKILL` between the last page and its cursor | Events A, B and C once each: 3 awards, 2 players and 25 points. Saving the cursor after the data and saving both in one transaction gave the same result |
| HTTP 429 | Compare the refusal with the next request on the clock of the service, in 37 runs. Python's HTTP client confirms that the refusal arrived | The worker came back after 1.023 to 1.133 seconds when it was asked to wait one, and after 2.025 seconds when it was asked to wait two |
| Repeated page | Compare the SHA-256 of the pages that the service sent with the pages that the database kept | One page arrived for two places in the feed. It was kept for both and counted once |
| Crash before the cursor update | Read the exit status, the last statement that SQLite announced and a copy of the database | The worker died from signal 9 before `INSERT INTO saved_cursor`. Its successor asked for the last page again |
| Crash before any statement | Kill a new worker before its first SQL statement, another one before its second, and so on. Compare awards, contradictions, pages and cursor with the states that the design allows. Then let a successor finish. Two of the 14 maps contradict an event after its award was saved | 604 kills, and 353 of them left a half-written file. With the event ID, both safe designs ended like a full pass after all 278 kills. Saving the cursor first lost an event after 33 of 94 |
| Unsafe designs | Run all 72 combinations of faults, cursor order and key. Compare each result with a prediction on paper | 20 were right and 52 were wrong, each in the predicted way |
| Next sync | One delivery appears after the first sync | The second sync asked only for that delivery and saved the cursor behind it |
| Kept input | DuckDB on the host runs the same `increment.sql` over the kept pages of each run | Each of the 72 replays gave the digest that its own run had published |
| Larger feed | Six runs with up to 361 deliveries of 300 events. Some IDs differ only in case, one total needs more than 32 bits, and 12 events have contradictory versions. The service answers 429 and 503, cuts answers off, sends the previous or an older page and stays down for six requests. In four runs, 40 workers in all die at random moments | 288 awards and 24 quarantined versions, equal to a full pass over the feed. No worker came back earlier than asked, and no commit wrote more than 62 rows |
| Failed sync | The service stays down behind the first page | The sync gave up after six failed answers in a row. The run failed, and readers still saw the last complete snapshot |

The checks do not use the worker's own log. [How the check judges](../../ingestion/README.md#how-the-check-judges) lists the witnesses.

### Measured recovery

These times come from the recorded run with all three faults and the cursor after the data. They count from the start of the supervisor.

| Moment | Seconds |
| --- | --- |
| First failure, the kill | 1.050 |
| Detection, the supervisor reads the exit status | 1.052 |
| Restart of the next worker | 1.055 |
| Recovery, that worker has reached the end of the feed | 1.064 |

The host confirmed the published result 1.96 seconds after the run had started. In all 36 combinations with a crash, a successor had finished 8 to 69 milliseconds after the kill. The feed holds four deliveries, so these times say nothing about a larger one.

## Review outcome

AI reviewers read the change and reproduced each defect before reporting it. They do not replace the stage reviewer.

| Pass | Scope | Result |
| --- | --- | --- |
| 1 | First program and check, four reviewers | 13 of 19 deliberately broken programs passed the check, because it believed the worker's own log |
| 2 | Whole change, four reviewers | 20 more broken programs passed, for example one that commits without a journal and one that forgets an event after six pages |
| 3 | The pull request, three reviewers and a fourth one who tried to refute them | 20 confirmed findings, four of them important. No crash map withdrew an award. On the page, a merge with wrong points got a check mark, an event in quarantine looked lost, and a changed `increment.sql` was not shown |
| 4 | The changes after the second stage review, two reviewers | 12 findings, three of them important. A correct program with another backoff or another default page size failed the check, and the page drew points that a changed program had not stored |
| GitHub | Automated reviews by Codex and Graphify | Five defects. The worker forgot how long to wait if a 429 broke off, and it did not say which page nobody could read. The check crashed for a worker that stops after each page. The page took a retry with reordered fields for a contradiction, and called an engine that died during a query unavailable |

All of them are fixed, and tests cover the fixes. The second pass stopped early at a usage limit, so only its finished experiments count.

The reviewers found no wrong result of the safe designs. Among other things, they tried 85 larger runs with 828 kills, 173 histories with up to three workers at once and 1,975 kills, and an answer that ends after each of its bytes. They did this before the last changes to the worker. For the final code, 112 larger runs with random kills passed, half of them on busy cores.

`tests/test_ingestion_checks.py` repeats 64 broken programs without Docker, and the matching check must notice each of them. It also requires that harmless changes pass, for example SQLite's write-ahead mode, shorter pauses, a slow disk, a lost connection and a worker whose log is silent or invented.

### Stage review by Codex

Codex CLI 0.172.0 with `gpt-6.3-astra` reviewed the stage on 2026-12-23. Claude started the sessions and wrote their tasks. They ran on the same Mac, each in a fresh clone with a new Python 3.12 environment, and Codex could write only inside that clone. The package index was out of reach at that time, so Codex used the cached DuckDB package and the local image with the pinned digest.

| Reviewed revision | Verdict |
| --- | --- |
| `d3c2a91`, the first version of the pull request | Pass, with twelve findings that do not block it. All ten checks of S2 and all nine of S1 passed. All 72 combinations gave the recorded verdicts, awards and digests |
| `40b3793`, after the fixes for those and other findings | Pass, with eleven findings that do not block it. All checks passed again, and all 72 combinations agreed with the record |

Both times, Codex also repeated the requirement with its own supervisor in place of `acceptance.py`. In the first review, its broken programs showed that the check had missed a crash map with 41 points, a map without its last commit, a page kept under the wrong cursor and a service that never asked for a wait. Its other findings concern totals above 32 bits, an empty feed, the browser merge and some wording in the documents. `1500c85` and `205e7b3` fix them.

The second review found narrower gaps. The check had believed the service that a 429 was sent, had not compared the contradictions and pages of every kill, and could be confused by a worker that logs an event named `started`. The page did not compare quarantined versions. `9c7005d` fixes these gaps. Three findings remain by design. The digest of the evidence reveals an edit, but it is no signature. No check requires that a kill leaves a half-written file, because a program in write-ahead mode never does. The command prints how many did. And the check limits only the rows that a commit writes, so a unit test reads the query plans to find a statement that scans a whole table.

### Closing review

Codex reached its usage limit before it could see the changes after `40b3793`. A Claude agent that had not written any of them therefore did the closing review of `8d7f2c6`, with the task that was written for Codex. It belongs to the same model family as the owner, so it does not replace Codex.

It passed the stage. In a fresh clone with a new environment and real containers, all ten checks of S2 and all nine of S1 passed, and all 72 combinations gave the recorded verdicts, awards and digests. It also repeated the requirement without `acceptance.py` and recomputed the numbers in this document. It found eight of the eleven findings from the second review fixed. The other three are the limits above. It had four findings of its own that do not block the stage. The most useful one was a missing test: a worker that obeys Retry-After only on its first try would have passed. `test_a_refusal_counts_on_every_try` now covers it. The README now explains why the check expects `BEGIN IMMEDIATE`. The other two concern the first two limits.

### Change in S3

S3 builds its [warehouse](WAREHOUSE.md) from the pages that this stage publishes. The ingestion has not changed since `8d7f2c6`. Its evidence was recorded again at `567b81a`, because the runner of the workspace can now choose between two images and holds larger projects. All ten checks passed.

### Change after S3

The first CI run of `main` after S3 stopped the release at a correct program. `test_another_correct_program_passes_as_well` gives the worker shorter pauses, and the check said that it hardly paused after failed answers. The check had compared the average pause with the usual gap between two requests. A slow disk makes that gap longer, but not the pause. With every commit slowed down by 15 milliseconds, the old rule even rejected the program of this stage.

`23ae0dd` asks for a fixed minimum instead, 20 milliseconds on average. The service reads its clock before it answers, so a delay can only add to a measured pause. The worker of this stage pauses for 72 milliseconds on average, and the correct variant with half the pauses for 37. A worker without pauses reached up to 8.4 milliseconds while 32 busy processes shared 8 cores. The test now also slows down every commit, so the old rule fails in every run and not only on a slow computer. The program of this stage has not changed.

The evidence was recorded again at `23ae0dd`, from a clean clone with its own environment. All ten checks passed, and the times above come from this record. On the same Mac, 310 Python tests, 95 in Chromium and 58 in Node ran without a failure. Nine of the Python tests need dbt and were skipped there, but GitHub Actions runs them.

Codex CLI 0.172.0 reviewed the change with its evidence at `d9106f9` on 2026-12-24 and passed it. It repeated the acceptance check with real containers, and all ten checks passed. In its own experiments, a worker with half the pauses passed, and one with a quarter of them failed. It could not produce a delay that shortens a measured pause. Its three findings do not block the stage, and two of them are older than this change. They are listed under [Open gaps](#open-gaps).

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S2. Owner: Claude (AI agent). Reviewer: Codex (AI agent) |
| Branch and base revision | `claude/data-engineering-studio-review-15571f`, based on `f2bfa9f` |
| New files | `ingestion/`, `site/ingestion*`, `tests/test_ingestion_*`, `tests/ingestion_*.py`, `docs/evidence/ingestion.json` and this record |
| Changed files | `workspace_runner/lab.py`, `lakehouse/runner/server.py`, `scripts/build_site.py`, `scripts/analytics_assets.py`, `browser_sql/build.mjs`, `site/duck-engine.js`, `site/index.html`, `site/workspace.html`, `site/interview-code.js`, `workspace_runner/acceptance.py`, three existing test files, `.github/workflows/ci.yml`, both README files, the build plan and the S1 record with its evidence |
| Interfaces affected | The local runner gains `/api/ingestion` routes. `/api/workspace` keeps its requests and answers. Another exercise can now extend `workspace_runner.lab.Lab`. The SQL pages in the browser use the `eh` build of DuckDB, because the older one hides SQL errors. It needs WebAssembly exceptions, which the major browsers have supported since 2022. An engine that cannot load now says so in `error.unavailable` |
| Reproduction | The command above. [Setup and environment](../../ingestion/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](ingestion.json) hold the code, input and output digests |
| Rollback | Revert the merge. It also brings back the earlier S1 evidence. The older runner ignores `.workspaces/projects/rewards-ingestion/`, so delete that folder only if you no longer need it |
| Commit and CI | [Pull request](https://github.com/arslanmit/data-engineering-studio/pull/4), with the results of GitHub Actions on Ubuntu 24.04 |
| Next action | S3 can model `awards`, `quarantine` and `player_totals`. Its full refresh reads all of `raw_pages`, and its backfill replays a range of them in the order of `load` |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m ingestion.acceptance`, from a clean clone with its own environment | 10 of 10 passed, 95 runs recorded |
| `python -m workspace_runner.acceptance`, from the same clone | 9 of 9 passed, 24 choices recorded |
| `STUDIO_TEST_DOCKER=1 python -m unittest discover -s tests` | 264 passed |
| `site_smoke.py`, the public pages in Chromium | 24 passed |
| `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 13 and 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 21, 13 and 1 passed |
| `node --test` for page logic and planning formulas | 37 passed |
| `python -m lakehouse.runner.smoke`, the notebook with real Spark cells | 10 passed |
| GitHub Actions on Ubuntu 24.04, which runs all of the above | Passed at `8d7f2c6` |

## Open gaps

- Of the changes after `40b3793`, Codex has reviewed only the pause rule. The others concern the acceptance check, the page and the documents. In the worker, they concern the error for a page that nobody can read and comments at the end of a SQL file.
- On a computer so slow that a worker needs 20 milliseconds to come back, the check would not notice a missing pause. Codex showed this with a service that held back failed answers for 25 milliseconds.
- Two older rules can still reject a correct program on an extremely slow computer. Codex delayed the start of every worker by half a second, and the random kills then hit fewer than three places in the feed. In 64 runs with a start delayed by 25 to 200 milliseconds, the check passed, but some of them reached only the three places that it requires. It also held back a refusal for more than five seconds, and the worker had given up on it by then. No run on GitHub Actions has failed for either reason so far.
- Every run starts with an empty database in the memory of its container. A later run does not continue from an earlier snapshot.
- Power loss, a lost container and a full disk are untested. The checks kill processes, and the operating system keeps everything that a killed process has written.
- The database is SQLite. Other databases commit in the same order but have not been tested.
- The service is synthetic and speaks plain HTTP on the loopback address. Real sources, TLS, authentication and parallel partitions are not covered.
- An event that appears behind a saved cursor is never read. [What the guarantee needs](../../ingestion/README.md#what-the-guarantee-needs) lists every assumption.
- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- The recorded manifests name the commit that holds the code. The evidence itself was added in the next commit.
