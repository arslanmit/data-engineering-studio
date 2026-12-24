# Warehouse Backfill · S3

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/warehouse.html) · [Recorded JSON](warehouse.json) · [Models and guarantee](../../warehouse/README.md)

Status: passed on 2026-12-24 (UTC). The stage reviewer, Codex, reproduced the acceptance check for the final code at `0dc9962` and passed it. The check also passes on GitHub Actions.

## Acceptance check

```sh
.venv/bin/python -m warehouse.acceptance
```

[Install the requirements and build the image](../../warehouse/README.md#run-it) first. The command performs 23 runs in real containers with original synthetic data and a temporary directory. It took between 106 and 160 seconds here. The runs used dbt 1.11.7 and DuckDB 1.5.1 on a local arm64 Docker engine with 512 MB of memory and one CPU per run.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| Full refresh and incremental backfill | Build loads 1 to 4, skip three loads, build load 8, then come back for loads 4 to 7. Build everything again in an empty database. Compare all rows of five tables for each of the eight combinations of a late award, a contradiction and a late move. A calculation in plain Python says which rows are right | The safe design ended with the same rows as the refresh all eight times, and both were right. With all three surprises: 4 awards and 26 points, 8 for team Elk and 18 for team Owl |
| Validity intervals | The versions of a player must cover all time from 1900 to 9999, and each one must start where the one before ends. Every move must show in them, and every version must start with a move | No gap, no overlap, no lost move and no invented version in the 16 warehouses of the story and after the 40 finished builds of the larger feeds |
| Foreign keys | Each award must point to exactly one version of its own player that was valid at that moment, and to its own day in the calendar | All awards of the same 56 states fit |
| Totals | The [ingestion stage](INGESTION.md) counts awards and points of each player with its own SQL, from the same pages. Compare them with the awards and with the sum over all teams | Equal in the same 56 states |
| Input | Send the deliveries through the ingestion stage again and compare SHA-256 | It published the pages of this stage byte for byte, and the same awards and contradictions |
| Unsafe designs | Run all 96 combinations of surprises and designs. Compare each award and its team with a prediction on paper | 18 were right and 78 were wrong, each in the predicted way |
| Tests of the dbt project | Work out for each of these 192 warehouses which of the 15 tests must fail | All tests ran, and exactly those failed. No test blamed a right warehouse |
| Larger feeds | Three runs with up to 104 deliveries of 78 events and up to 156 deliveries of moves. They skip loads, repeat them, and come back in another order. Six builds are killed, and each run has a `--full-refresh` in the middle | After each of the 40 finished builds, every table equaled the calculation for the loads that the database had read by then. Each run published the tables that its last backfill had left |
| What a build may touch | Replace every load that a build must not read by a decoy with other players and points. Compare the rows of players without news before and after each build, also their build number | No decoy got into a table. 2,461 times, a row of a player without news stayed as it was |
| Killed build | Kill the backfill with `SIGKILL` before its first change to the database, another one before its second, and so on. Then repeat the same loads | 50 kills, four of them between a deletion and the insertion that belongs to it. No table was half written, and every repeated build was right |
| Failed test | Let the tests of the project stop a build with a wrong design | The run failed, and readers still saw the last complete snapshot |
| Order of the rows | Fill the raw tables in another order | The same rows after each build |
| Isolation | Put the probe of [stage S1](WORKSPACE.md) into a dbt project | No network, host files or privileges, and no data of another project. The limits held |

The checks do not ask dbt whether a warehouse is right. [How the check judges](../../warehouse/README.md#how-the-check-judges) lists the witnesses.

### When both builds agree and are wrong

In 11 of the 78 wrong cases, the backfill ended with the same rows as the full refresh. All of them match versions with `BETWEEN`, so an award in the moment of a move counts for both teams. The refresh makes the same mistake. The gate of this stage therefore needs more than the comparison: the keys and the totals show all 11 cases.

### What a dead build leaves behind

dbt commits each table on its own. A build that dies leaves complete tables that do not fit each other.

| Builds that died | `quarantine` | `dim_player` | `fct_award` | `team_points` |
| --- | --- | --- | --- | --- |
| 12 | old | old | old | old |
| 28 | new | old | old | old |
| 4 | new | new | old | old |
| 4 | new | new | new | old |
| 2 | new | new | new | new |

Between a crash and the repetition, readers of this database could therefore see new versions beside old awards. A run of the workspace publishes only after its last build, so its readers never do.

## Review outcome

### Stage review by Codex

Codex CLI 0.172.0 with `gpt-6.3-astra` reviewed the stage on 2026-12-24. Claude started both sessions and wrote their tasks. They ran on the same Mac, each in a fresh clone from GitHub with a new Python 3.12 environment, and Codex could write only inside that clone.

| Reviewed revision | Verdict |
| --- | --- |
| `1610ba0` | Fail, with one finding that blocks the stage and three that do not |
| `0dc9962`, the final code | Pass, with one finding that does not block it |

In the first review, Codex reproduced the acceptance check. All 13 checks passed, and so did the nine of S1 and the ten of S2. The verdicts of the 96 choices, the tables after the 54 kill attempts and the digests of the larger feeds were the recorded ones. With its own program and its own data, it then found a wrong result:

- **Blocking.** A player who moved into a team exactly at `1900-01-01T00:00:00Z` got two versions with the same key, and an award counted twice in `team_points`. Both builds agreed on it. Only the tests of the project complained. The README had excluded older moves, but not this moment. The version Unknown now gives way to such a move, and the larger feeds contain one.
- The story judged only the last two builds, so a wrong total after build 2 passed. All four are judged now.
- The page said that nothing reports a late award that a design has lost, although two tests of the project do.
- The README said that the cost of a build does not grow with the whole warehouse. Only what it writes for the players does not.

`0dc9962` fixes all of them. In the second review, all 13 checks passed again, and Codex found no difference between its run and the recorded one: 96 verdicts, 54 kill attempts, 46 builds of the larger feeds and the output digests of all runs that do not depend on the clock. It repeated its own program at the first moment of 1900 and tried further borders, such as both ends of the calendar, two moves in one moment and contradictions between players. The safe design was right every time.

Its remaining finding concerns the question whether versions and moves fit. The question does not notice a version that is split at a move into the same team, or a player who appears nowhere in the source. Neither gives a point to a wrong team. The acceptance check notices both, because it also compares every table with the calculation.

### Experiments of the owner

`tests/test_warehouse_checks.py` breaks the project in 76 ways: 57 times the models, the tests or the input, and 19 times the supervisor or its list of builds. The check that is meant to notice did so each time. A run that breaks off does not count as noticed. Six projects that build the same tables in another way pass every check, for example one with other keys and one with four threads.

Earlier versions of the check missed some of these faults, and the feeds and checks changed because of them:

- Every player appeared in almost every load, so nobody noticed a build that had no news about somebody. Most players now appear in few loads, some return to an earlier team, and some lose their only award.
- The supervisor could have built everything again and called it a backfill. The builds that it reports are now compared with the plan, the rows of players without news must keep their build number, and decoys replace the loads that a build must not read.
- No kill fell between a deletion and its insertion, because dbt announces both as one statement. The supervisor now runs each statement on its own, and a strategy that commits between them is noticed.
- A late move could get lost without a complaint, because the versions still followed each other. The check, a new test of the project and a query on the page now ask whether every move shows in the versions, and whether every version starts with a move.
- No feed contradicted the partition or the schema version of an event, and no award was worth nothing.
- Nobody compared the published tables with those of the last build, and a removed test of the project left no trace.

The final models also passed 40 further histories of the same kind, with 586 builds and 80 kills in all. A second generator and a second judge, written apart from the first ones, tried 140 histories with 1,223 builds, 60 of them with the final models. They held empty pages, an event twice on one page, three versions of an event, negative points, moves in the first moment of 1900 and loads in reverse order. No table was wrong.

### Automated reviews on GitHub

Codex reviewed `ff50230` when the pull request was opened and had no finding. Graphify showed ten findings for the same revision. One was right, a docstring that promised too much. Three describe limits of the unsafe design `close_current`, which its comment and the README now name. The other six misread the code, for example the lock file, whose diff was shortened. Its review of `cd5757c` had two more. One misread `news`. The other is right: the check builds the same set again for each row, which costs about a second. This waits for the next change of that file, because any change there makes the recorded evidence stale. GitHub Actions found a broken project that was only broken on macOS, because it relied on the order of a hash table.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S3. Owner: Claude (AI agent). Reviewer: Codex (AI agent) |
| Branch and base revision | `claude/goofy-nash-9dff9d`, based on `30b1e93` |
| New files | `warehouse/`, `workspace_runner/images/dbt/`, `site/warehouse*`, `tests/test_warehouse_*`, `tests/warehouse_*.py`, `docs/evidence/warehouse.json` and this record |
| Changed files | `workspace_runner/container.py`, `workspace_runner/runs.py`, `workspace_runner/lab.py`, `lakehouse/runner/server.py`, `scripts/build_site.py`, `.github/workflows/ci.yml`, five scripts and three pages in `site/`, `tests/site_smoke.py`, `tests/test_workspace_runs.py`, four README files, the build plan, and the records of S1 and S2 with their evidence |
| Interfaces affected | A project of the workspace that contains a `dbt_project.yml` runs in a second image, `studio-dbt:1.11.7`, which must be built once. It gets 1 MB of shared memory of its own and 64 MB in `/tmp`. Every other project keeps its image and its restrictions. The local runner gains `/api/warehouse` routes. A release now waits for a sixth job, `warehouse` |
| Reproduction | The command above. [Setup and environment](../../warehouse/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](warehouse.json) hold the code, input and output digests |
| Rollback | Revert the merge. It also brings back the earlier evidence of S1 and S2. The older runner ignores `.workspaces/projects/rewards-warehouse/`, so delete that folder only if you no longer need it. `docker image rm studio-dbt:1.11.7` frees the image |
| Commit and CI | [Pull request](https://github.com/arslanmit/data-engineering-studio/pull/5), with the results of GitHub Actions on Ubuntu 24.04 |
| Next action | S4 can block a release with these checks. `stop_on_failed_test` makes a run publish nothing when a test of the project fails, and a manifest already holds the digests of input, code and output. S7 can build its metrics on `fct_award`, `dim_player` and `dim_date` |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m warehouse.acceptance`, from a clean clone of `0dc9962` with its own environment. The image had been built without a cache | 13 of 13 passed, 22 runs recorded |
| `python -m ingestion.acceptance` and `python -m workspace_runner.acceptance`, from a clean clone of `e617674`. Their code has not changed since | 10 of 10 and 9 of 9 passed, 95 runs and 24 choices recorded |
| `STUDIO_TEST_DOCKER=1 STUDIO_TEST_DBT=1 python -m unittest discover -s tests` | 301 passed |
| `site_smoke.py`, the public pages in Chromium | 26 passed |
| `warehouse_smoke.py`, `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 10, 13 and 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 21, 13 and 1 passed |
| The local page with the real runner and real containers, three designs | The page showed the expected verdict after 4 to 7 seconds each |
| `node --test` for page logic and planning formulas | 51 passed |
| `bash analytics_dbt/check.sh`, the older dbt project | Passed |
| `python -m lakehouse.runner.smoke`, the notebook with real Spark cells | 10 passed |
| GitHub Actions on Ubuntu 24.04, which runs all of the above except the local page with real containers | Passed at `3452e7a` |

## Open gaps

- Every run starts with an empty database in the memory of its container. Within a run, the database outlives each build. A later run does not continue from an earlier snapshot.
- The checks kill processes. Power loss, a lost container and a full disk are untested.
- Two builds at the same time are untested. The project expects one.
- The database is DuckDB with one thread. The models use some of its own SQL and have not run in another warehouse.
- The moves of the players are a second synthetic source. No earlier stage ingests them, so nothing checks their way into the warehouse.
- A source that changes a load after it has arrived, or that deletes an award without a new event, is not covered. [What the guarantee needs](../../warehouse/README.md#what-the-guarantee-needs) lists every assumption.
- The questions on the page and the tests of the dbt project do not notice every superfluous row, as the second review shows. Only the comparison with a full refresh or a calculation does.
- The check says that a design is right, not that it is cheap. The feeds are too small to compare the cost of a build.
- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- The recorded manifests name the commit that holds the code. The evidence itself was added in the next commit.
