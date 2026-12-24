# Warehouse Backfill · S3

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/warehouse.html) · [Recorded JSON](warehouse.json) · [Models and guarantee](../../warehouse/README.md)

Status: passed on 2026-12-24 (UTC). The stage reviewer, Codex, reproduced the acceptance check for the final code at `f80ba72` and passed it. The check also passes on GitHub Actions.

## Acceptance check

```sh
.venv/bin/python -m warehouse.acceptance
```

[Install the requirements and build the image](../../warehouse/README.md#run-it) first. The command performs 23 runs in real containers with original synthetic data and a temporary directory. It took between 106 and 160 seconds here. The runs used dbt 1.11.7 and DuckDB 1.5.1 on a local arm64 Docker engine with 512 MB of memory and one CPU per run.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| Full refresh and incremental backfill | Build loads 1 to 4, skip three loads, build load 8, then come back for loads 4 to 7. Build everything again in an empty database. Compare all rows of five tables for each of the eight combinations of a late award, a contradiction and a late move. A calculation in plain Python says which rows are right | The safe design ended with the same rows as the refresh all eight times, and both were right. With all three surprises: 4 awards and 26 points, 8 for team Elk and 18 for team Owl |
| Validity intervals | The versions of a player must cover all time from 1900 to 9999, and each one must start where the one before ends. Every move must show in them, and every version must start with a move | No gap, no overlap, no lost move and no invented version in the 16 warehouses of the story and after the 42 finished builds of the larger feeds |
| Foreign keys | Each award must point to exactly one version of its own player that was valid at that moment, and to its own day in the calendar | All awards of the same 58 states fit |
| Totals | The [ingestion stage](INGESTION.md) counts awards and points of each player with its own SQL, from the same pages. Compare them with the awards and with the sum over all teams | Equal in the same 58 states |
| Input | Send the deliveries through the ingestion stage again and compare SHA-256 | It published the pages of this stage byte for byte, and the same awards and contradictions |
| Unsafe designs | Run all 96 combinations of surprises and designs. Compare each award and its team with a prediction on paper | 18 were right and 78 were wrong, each in the predicted way |
| Tests of the dbt project | Work out for each of these 192 warehouses which of the 15 tests must fail | All tests ran, and exactly those failed. No test blamed a right warehouse |
| Larger feeds | Three runs with up to 114 deliveries of 84 events and up to 156 deliveries of moves. They skip loads, repeat them, and come back in another order. Six builds are killed, and each run has a `--full-refresh` in the middle | After each of the 42 finished builds, every table equaled the calculation for the loads that the database had read by then. Each run published the tables that its last backfill had left |
| What a build may touch | Replace every load that a build must not read by a decoy with other players and points. Compare the rows of players without news before and after each build, also their build number | No decoy got into a table. 2,910 times, a row of a player without news stayed as it was |
| Killed build | Kill the backfill with `SIGKILL` before its first change to the database, another one before its second, and so on. Then repeat the same loads in the database that the kill has left | 50 kills, four of them between a deletion and the insertion that belongs to it. No table was half written, and every repeated build was right |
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

Codex CLI 0.172.0 with `gpt-6.3-astra` reviewed the stage on 2026-12-24. Claude started the sessions and wrote their tasks. They ran on the same Mac, each in a fresh clone with a new Python 3.12 environment, and Codex could write only inside that clone.

| Reviewed revision | Verdict |
| --- | --- |
| `1610ba0` | Fail, with one finding that blocks the stage and three that do not |
| `0dc9962` | Pass, with one finding that does not block it |
| `f80ba72`, the final code | Pass, with four findings that do not block it |

In the first review, all 13 checks passed, and so did the nine of S1 and the ten of S2. The verdicts of the 96 choices, the tables after the 54 kill attempts and the digests of the larger feeds were the recorded ones. With its own program and its own data, Codex then found a wrong result:

- **Blocking.** A player who moved into a team exactly at `1900-01-01T00:00:00Z` got two versions with the same key, and an award counted twice in `team_points`. Both builds agreed on it. Only the tests of the project complained. The README had excluded older moves, but not this moment. The version Unknown now gives way to such a move, and the larger feeds contain one.
- The story judged only the last two builds, so a wrong total after build 2 passed. All four are judged now.
- The page said that nothing reports a late award that a design has lost, although two tests of the project do.
- The README said that the cost of a build does not grow with the whole warehouse. Only what it writes for the players does not.

In the second review, all 13 checks passed again, and Codex found no difference between its run and the recorded one. It tried further borders, such as both ends of the calendar, two moves in one moment and contradictions between players. The safe design was right every time. Its remaining finding concerns the question whether versions and moves fit. The question does not notice a version that is split at a move into the same team, or a player who appears nowhere in the source. Neither gives a point to a wrong team, and the acceptance check notices both, because it also compares every table with the calculation.

In the third review, Codex ran the check twice, once with an image that it had built itself. All 13 checks passed both times, and nothing differed from the recorded verdicts, output digests, kill attempts and larger feeds. It counted the kills and the untouched rows on its own, and it found that the check rejects a missing kill, a break between two builds and missing tests. Its findings:

- The check of the row order compares two lists of raw rows, but it does not ask whether both are complete. Evidence from which somebody has removed one of them would pass. Codex compared all four recorded builds itself: each had the same rows in another order.
- The page looks for `calendar_end` in the text of `dbt_project.yml`. A sentence with an older date in another variable can mislead it, and the page then calls a right calendar wrong. The acceptance check does not use this.
- One of the 66 kill attempts must come after the last change, so 65 changes fit, not 66. The check also expects the keywords of dbt in their present spelling.
- One sentence on the page forgot that build 4 reads moves too.

The README and the sentence on the page are corrected. The others are open gaps, because each change of the check would need new evidence and a new review.

### Attacks by other agents

After the second review, four Claude agents tried to refute what the owner had answered to the automated reviews below, and looked for defects that everybody had missed. They belong to the same model family as the owner, so they do not replace Codex. Each one had to reproduce what it reported.

They could not break the safe design. One of them replayed 6,302 random histories with 31,563 builds and judged them with a calculation of its own. But they found 35 defects around it, in the check, the supervisor, the page and the documents. The most important ones:

- A supervisor that skipped the whole crash map passed, and evidence without kills, verdicts or audits was accepted.
- Three ordinary mistakes in a model passed, because no feed held their case: an event that contradicts itself on one page, a player with two stays in one team on one day, and a day that loses its only award.
- The evidence stayed valid after a change in the ingestion stage or in the recipe of the image.
- Nothing showed that a repeated build used the database that the kill had left, that the tests ran in the larger feeds, or that the moves lay in another order.
- A version without an end passed the test of the project that is meant to find it.
- The supervisor stopped at correct projects, for example with an ephemeral model or with a test that asks for rows.
- On the page, both columns of the comparison were swapped if a learner added a build behind the full refresh. A longer calendar made a right warehouse look wrong. Two explanations gave a wrong reason or claimed a success that no build had shown. The SQL box refused valid queries, for example those with a comment in front.

Two more agents then attacked only what had changed since the second review. They found 15 defects:

- Any disabled model or test stopped the supervisor before its first build, because the locked version of dbt cannot copy such a project. An earlier fix had brought this in.
- Three kinds of correct projects were blamed: one with decimal points, one whose build ends before its kill, and one that lets dbt put a comment in front of each statement.
- A long comment froze the page for seconds, because its pattern needed eight times longer for twice the text. The story also denied changes that a learner's own design had made.
- The command line gave a project smaller limits than the page did after its settings had been deleted.

All of them are fixed or, where the project has a limit, named in the README. The recorded evidence of this stage and the third review belong to the code with these fixes.

### Experiments of the owner

`tests/test_warehouse_checks.py` breaks the project in 88 ways: 65 times the models, the tests or the input, and 23 times the supervisor or its list of builds. The check that is meant to notice did so each time. A run that breaks off does not count as noticed. Thirteen projects that build the same tables in another way pass every check, for example one with other keys, one with four threads, one with decimal points and one that keeps the points of the teams in a view.

Earlier versions of the check missed some of these faults, and the feeds and checks changed because of them. No kill fell between a deletion and its insertion, because dbt announces both as one statement. A late move could get lost without a complaint, because the versions still followed each other. Nobody compared the published tables with those of the last build.

The final models also passed 36 more histories from the generator of the larger feeds, with 576 builds of which 72 were killed. A second generator and a second judge, written apart from the first ones, tried 140 histories with 1,223 builds, 60 of them with the final models. They held empty pages, an event twice on one page, three versions of an event, negative points, moves in the first moment of 1900 and loads in reverse order. No table was wrong.

### Automated reviews on GitHub

Codex reviewed `ff50230` when the pull request was opened and had no finding. Graphify showed 14 findings in three reviews. Three were right: a docstring that promised too much, a set that was built again for each row, and awards without points that were reported as awards with a wrong key. Three describe limits of the unsafe design `close_current`, which its comment and the README now name. The other eight misread the code. One of them pointed at the SQL box for a wrong reason, and the box did refuse valid queries. GitHub Actions found a broken project that was only broken on macOS, because it relied on the order of a hash table.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S3. Owner: Claude (AI agent). Reviewer: Codex (AI agent) |
| Branch and base revision | `claude/goofy-nash-9dff9d`, based on `30b1e93` |
| New files | `warehouse/`, `workspace_runner/images/dbt/`, `site/warehouse*`, `tests/test_warehouse_*`, `tests/warehouse_*.py`, `docs/evidence/warehouse.json` and this record |
| Changed files | Five programs in `workspace_runner/`, `lakehouse/runner/server.py`, `scripts/build_site.py`, `.github/workflows/ci.yml`, six scripts and three pages in `site/`, `tests/site_smoke.py`, `tests/test_workspace_runs.py`, `tests/test_workspace_store.py`, four README files, the build plan, and the records of S1 and S2 with their evidence |
| Interfaces affected | A project of the workspace that contains a `dbt_project.yml` runs in a second image, `studio-dbt:1.11.7`, which must be built once. It gets 1 MB of shared memory of its own and 64 MB in `/tmp`. Every other project keeps its image and its restrictions. A project can hold 64 files instead of 32, and a deleted `project.json` brings back the limits of its exercise. The local runner gains `/api/warehouse` routes. A release now waits for a sixth job, `warehouse`, which runs in four parts side by side |
| Reproduction | The command above. [Setup and environment](../../warehouse/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](warehouse.json) hold the code, input and output digests |
| Rollback | Revert the merge. It also brings back the earlier evidence of S1 and S2. The older runner ignores `.workspaces/projects/rewards-warehouse/`, so delete that folder only if you no longer need it. `docker image rm studio-dbt:1.11.7` frees the image |
| Commit and CI | [Pull request](https://github.com/arslanmit/data-engineering-studio/pull/5), with the results of GitHub Actions on Ubuntu 24.04 |
| Next action | S4 can block a release with these checks. `stop_on_failed_test` makes a run publish nothing when a test of the project fails, and a manifest already holds the digests of input, code and output. S7 can build its metrics on `fct_award`, `dim_player` and `dim_date` |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m warehouse.acceptance`, from a clean clone of `f80ba72` with its own environment. The image had been built without a cache | 13 of 13 passed, 22 runs recorded |
| `python -m ingestion.acceptance` and `python -m workspace_runner.acceptance`, from a clean clone of `567b81a`. Their code has not changed since | 10 of 10 and 9 of 9 passed, 95 runs and 24 choices recorded |
| `STUDIO_TEST_DOCKER=1 STUDIO_TEST_DBT=1 python -m unittest discover -s tests` | 309 passed |
| `site_smoke.py`, the public pages in Chromium | 26 passed |
| `warehouse_smoke.py`, `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 10, 13 and 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 21, 13 and 1 passed |
| The local page with the real runner and real containers, three designs | The page showed the expected verdict after 4 to 7 seconds each |
| `node --test` for page logic and planning formulas | 58 passed |
| `bash analytics_dbt/check.sh`, the older dbt project | Passed |
| `python -m lakehouse.runner.smoke`, the notebook with real Spark cells | 10 passed |
| GitHub Actions on Ubuntu 24.04, which runs all of the above except the local page with real containers | The acceptance check, all broken projects, and the Python and Chromium suites passed at `76b6468`. The [pull request](https://github.com/arslanmit/data-engineering-studio/pull/5) shows the results of the last commit |

One rule of the [ingestion check](INGESTION.md#change-after-s3) changed after the merge. This stage uses the same module, so its evidence was recorded again at `23ae0dd`, from a clean clone with its own environment. All 13 checks passed. Apart from the code revision, times, random values, the ID of a rebuilt image and the digests that depend on them, the runs do not differ from the record of `f80ba72`. Nothing in `warehouse/` has changed.

## Open gaps

- Every run starts with an empty database in the memory of its container. Within a run, the database outlives each build. A later run does not continue from an earlier snapshot.
- The checks kill processes. Power loss, a lost container and a full disk are untested.
- Two builds at the same time are untested. The project expects one.
- The database is DuckDB with one thread. The models use some of its own SQL and have not run in another warehouse.
- The moves of the players are a second synthetic source. No earlier stage ingests them, so nothing checks their way into the warehouse.
- A source that changes a load after it has arrived, or that deletes an award without a new event, is not covered. [What the guarantee needs](../../warehouse/README.md#what-the-guarantee-needs) lists every assumption.
- The questions on the page and the tests of the dbt project do not notice every superfluous row, as the second review shows. Only the comparison with a full refresh or a calculation does.
- The third review names three small gaps in the check and on the page: incomplete evidence about the order of the rows, a misleading text beside the calendar, and dbt keywords in another spelling. None of them concerns the recorded runs.
- The check says that a design is right, not that it is cheap. The feeds are too small to compare the cost of a build.
- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- The recorded manifests name the commit that holds the code. The evidence itself was added in the next commit.
