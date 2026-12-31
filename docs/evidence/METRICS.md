# Semantic Metrics · S7

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/metrics.html) · [Recorded JSON](metrics.json) · [Definition and guarantee](../../metrics/README.md)

Status: built, and its review is pending. All 11 checks pass here in real containers. The stage passes when Codex, its reviewer, has reproduced them.

## Acceptance check

```sh
.venv/bin/python -m metrics.acceptance
```

[Install the requirements and build the image](../../metrics/README.md#run-it) first. The command starts 17 containers with original synthetic data and a temporary directory. It took between 156 and 194 seconds here. The runs used dbt 1.11.7 and DuckDB 1.5.1 on a local arm64 Docker engine with 512 MB of memory and one CPU per run.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| Cohort totals in SQL and in the export | Build loads 1 to 8, then 9, 10 and 11. After each build, a job of its own process writes the cohorts into a CSV file. Read each file with another reader, and compare every day and every total with the SQL report | Equal after each build, for all four combinations of refunds and on both computers. At the end, the cohort of 4 January had 8 points left, that of 5 January 30 and that of 7 January 7 |
| Right numbers | Work out the cohorts from the raw pages and refunds in plain Python, without SQL and without a library that knows time zones | Both reports were right after each of these builds, and after the 27 builds of the larger feeds |
| Late refunds | Compare the story with the one in which the refund of award D never came | Only 4 January changed, four days after it was first reported: from 4 points to 0, and the total of its cohort from 12 to 8. A refund in two parts ended like a refund in one |
| UTC boundaries | Put awards into the last and into the first second of a day, in UTC and on four other clocks. Export the same cohorts on computers with these five clocks, from 11 hours behind UTC to 14 hours ahead | The five files were equal byte for byte after all 27 builds. With a definition that asks the computer, five different files came out, and each showed the days of its own clock |
| Unsafe designs | Run all 128 combinations of three surprises and 16 designs. Compare each number, and the build that wrote it, with a prediction on paper | 51 were right and 77 were wrong, each in the predicted way. Only the safe design was right with every surprise |
| Reconciliation | Compare what `reconcile.sql` says about each of the 500 exported files with a second comparison in Python | The same answers. 104 files differed from SQL, in 2,981 numbers |
| Tests of the dbt project | Work out after each build which of the tests must fail | Exactly those failed. 16 of the 128 SQL reports in the stories were wrong, and at least one test noticed each of them |
| Totals of the source | The [ingestion stage](INGESTION.md) counts awards and points with its own SQL, from the same pages | Equal after every build of the safe design |
| Larger feeds | Three feeds with up to 124 deliveries of 94 awards and up to 97 deliveries of 79 refunds. Nine builds each: they skip loads, come back for them, repeat others, and start again in an empty warehouse | Right after all 27 builds. In each feed, more than 50 refunds counted. More than 20 did not, because they contradicted themselves or their award was not there |
| Order and repetition | Fill the raw tables in another order, and start each job twice | The same rows and the same files, byte for byte |
| Problem | Let a file that differs from SQL stop a run, and a failed test another one | Both runs failed. Readers still saw the last complete snapshot, and its report was right |

The checks never ask the project whether a report is right. [How the check judges](../../metrics/README.md#how-the-check-judges) lists the witnesses.

### When both reports agree and are wrong

Both reports read one definition. So they agree on every mistake in it, and in 29 of the 77 wrong combinations their comparison finds nothing. The table shows who notices what.

| Unsafe choice | SQL | File | Comparison of the reports | Tests of the project that fail |
| --- | --- | --- | --- | --- |
| Take the day from the session | right | wrong in Istanbul | names each number that differs | none |
| Append only new days | right | wrong after a late refund | names each number that differs | none |
| Book a refund on the day on which it arrives | wrong after a late refund | wrong | finds nothing | `refunds_stay_on_the_day_of_their_award` |
| Join each part of a refund | wrong after a refund in two parts | wrong | finds nothing | `cohorts_add_up` |
| Leave out awards that were refunded | wrong after a late refund | wrong | finds nothing | `cohorts_add_up`, `cohorts_start_with_the_first_award` and `refunds_stay_on_the_day_of_their_award` |

A comparison therefore belongs together with questions about the source. The [warehouse stage](WAREHOUSE.md#when-both-builds-agree-and-are-wrong) had found the same about two builds.

## Review outcome

### Stage review by Codex

Pending.

### Experiments of the owner

A script changed one place of the project at a time: names, numbers, conditions, joins, aggregates and whole lines of the SQL, and conditions, operators, constants and statements of the two programs. It gave 825 projects with another model, program or comparison, and 190 with another dbt test. 72 of them still pass. Each one was read, and none of them changes a report. They change names of folders and files that nobody else reads, words of an error or a comment, whether a job opens the database for writing, a time that only an unsafe design uses, or a sum over a single row.

`tests/test_metrics_checks.py` breaks the project in 72 ways, and the check that is meant to notice did so each time. A run that breaks off does not count as noticed. Thirteen projects that build the same reports in another way pass every check, for example one that keeps the cohorts in a table, one that finds the first award with a window, one that writes the columns and rows of the file in reverse order, and one that lets DuckDB write the file.

These experiments changed the check, the feeds and the project before anybody else had read them:

- No larger feed held a refund that differs from its first delivery by one second, a contradiction about the award in every feed, or a build that finds refunds and no award. The generator now adds all three.
- The calculation of the host stopped at an empty number instead of naming it as wrong.
- A run of one story also publishes its last report in tables of its own, and the check did not look at them. It now judges the report that readers keep after a failed run.
- The recorded designs break several conditions of one dbt test at once, so nobody would have missed one of them. `tests/test_metrics_lab.py` now asks each condition about small tables that are wrong in one way only.
- No recorded file holds a row twice, so nothing showed that the comparison would name it. `tests/test_metrics_reconcile.py` now shows it.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S7. Owner: Claude (AI agent). Reviewer: Codex (AI agent) |
| Branch and base revision | `claude/zen-moser-3dd845`, based on `7f2d9a5` |
| New files | `metrics/`, `site/metrics*`, `tests/test_metrics_*`, `tests/metrics_*.py`, `docs/evidence/metrics.json` and this record |
| Changed files | `lakehouse/runner/server.py`, `scripts/build_site.py`, `scripts/pictures.py`, `.github/workflows/ci.yml`, `site/stops.js`, `site/scenes-labs.js`, `tests/site_smoke.py`, `tests/languages_smoke.py`, `tests/language_support.py`, `tests/browser_smoke.py`, `tests/test_missions.py`, two README files and the build plan |
| Interfaces affected | The local runner gains `/api/metrics` routes. The map gains a stop after the lesson about growth, and that lesson now leads to it. The warehouse job of the CI also runs the acceptance check of this stage and its broken projects, and the gate job tests its local page. No program of an earlier stage has changed, so its evidence stays valid |
| Reproduction | The command above. [Setup and environment](../../metrics/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](metrics.json) hold the code, input and output digests |
| Rollback | Revert the merge. The older runner ignores `.workspaces/projects/rewards-metrics/`, so delete that folder only if you no longer need it |
| Next action | The review by Codex. After that, S8 can measure its retrieval in the same way: one definition, two reports, and a witness that uses neither |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m metrics.acceptance`, from a clean clone of `83ae9c9` with its own environment | 11 of 11 passed, 15 runs recorded |
| `STUDIO_TEST_METRICS=1 python -m unittest discover -s tests -p 'test_metrics_*.py'` | 40 passed, with 72 broken projects and 13 harmless changes |
| `python -m unittest discover -s tests` | 393 tests without a failure. 39 of them were skipped, because they need Docker or dbt or belong to the slow tests above |
| `site_smoke.py`, the public pages in Chromium | 33 passed |
| `metrics_smoke.py`, `release_smoke.py`, `warehouse_smoke.py`, `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 14, 12, 10, 13 and 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 34, 13 and 1 passed |
| `design_smoke.py` and `languages_smoke.py`, all 40 stops and the labs in German and Turkish. The drawings and this lab also with DejaVu Sans, the wider font of GitHub Actions | 19 and 4 passed |
| `node --test` for page logic, planning formulas and design rules | 115 passed |
| The local page with the real runner and real containers: four designs, a definition that does not build, a changed definition and a reload | The page showed the expected verdict each time, and the reason of the failure. No container was left |
| GitHub Actions on Ubuntu 24.04 | The pull request shows the results of the last commit |

## Open gaps

- Codex has not reviewed the stage yet.
- No check kills a job or a build here. The [warehouse stage](WAREHOUSE.md) kills builds, and the [release stage](RELEASE.md) shows how files reach their readers without a part of them.
- The refunds are a third synthetic source. No earlier stage ingests them, so nothing checks their way into the warehouse.
- Reports in local days are not covered. They need a definition of their own, and in many places a day with 23 or 25 hours.
- The definition is a dbt view. The semantic layer of dbt, MetricFlow, is not part of the locked image.
- The feeds span five days and four cohorts. The check says that a report is right, not that it is cheap.
- The tests against broken projects replace dbt by a stand-in. It gave the output digests of the recorded containers, but it knows only the parts of dbt that this project uses.
- The checks notice only what their cases show. A new variant of a broken project may pass.
- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- The recorded manifests name the commit that holds the code. The evidence itself was added in a later commit, and only the page has changed in between.
