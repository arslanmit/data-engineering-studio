# Semantic Metrics · S7

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/metrics.html) · [Recorded JSON](metrics.json) · [Definition and guarantee](../../metrics/README.md)

Status: passed on 2026-12-31 (UTC). All 12 checks pass for the final code at `17cf83a`, here and on GitHub Actions. The stage reviewer, Codex, failed three earlier versions, and its usage limit ended its last review before a verdict. The owner of the repository decided to close the stage without it. Claude agents that had not written the code did the [closing review](#closing-review).

## Acceptance check

```sh
.venv/bin/python -m metrics.acceptance
```

[Install the requirements and build the image](../../metrics/README.md#run-it) first. The command starts 27 containers with original synthetic data and a temporary directory. It took between 131 and 277 seconds here. The runs used dbt 1.11.7 and DuckDB 1.5.1 on a local arm64 Docker engine with 512 MB of memory and one CPU per run.

| Requirement | How it is tested | Observed |
| --- | --- | --- |
| Cohort totals in SQL and in the export | Build loads 1 to 8, then 9, 10 and 11. After each build, a job of its own process writes the cohorts into a CSV file. Compare the form of every line with the rules for the file, then every day and every total with the SQL report. Read each file with a second reader as well | The safe design: equal after each build, for all four combinations of refunds and on both computers. With all refunds, the cohort of 4 January had 8 points left at the end, that of 5 January 30 and that of 7 January 7 |
| Right numbers | Work out the cohorts from the raw pages and refunds in plain Python, without SQL and without a library that knows time zones | The safe design: both reports were right after each of these builds, and after the 27 builds of the larger feeds |
| Late refunds | Compare the story with the one in which the refund of award D never came | Only the cohort of 4 January changed, and only on the day of the award: the report of 8 January lowered it from 4 points to 0, and the total from 12 to 8. A refund in two parts ended like a refund in one |
| UTC boundaries | Put awards into the last and into the first second of a day, in UTC, on four other clocks and in London in summer, and also at the end of a leap year and after a 29 February. Export the same cohorts on computers with these five clocks, from 11 hours behind UTC to 14 hours ahead | The five files held the same rows after all 27 builds. With a definition that asks the computer, five different files came out, and each showed the days of its own clock |
| Unsafe designs | Run all 128 combinations of three surprises and 16 designs. Compare each day and each total of SQL, each row of the file with its whole date, and the build that wrote it, with a prediction on paper, after every build | 51 ended right and 77 wrong, each in the predicted way. Only the safe design was right with every surprise |
| Reconciliation | Compare what `reconcile.sql` says about each of the 532 exported files with a second comparison in Python. Both take the totals of SQL from its own table | The same answers. 108 files differed from SQL, in 3,377 numbers |
| Tests of the dbt project | Work out after each build which of the tests must fail | Exactly those failed. 16 of the 128 SQL reports in the stories were wrong, and at least one test noticed each of them |
| Totals of the source | The [ingestion stage](INGESTION.md) counts awards and points with its own SQL, from the same pages | Equal after every build of the safe design |
| Larger feeds | Three feeds with up to 130 deliveries of 100 awards and up to 104 deliveries of 83 refunds. Nine builds each: they skip loads, come back for them, repeat others, and start again in an empty warehouse | The safe design was right after all 27 builds. In each feed, more than 60 refunds counted. At least 17 did not, because they contradicted themselves or their award was not there |
| Order and repetition | Fill the raw tables in another order, and start each job twice | The same rows in every report and in every file |
| Problem | Publish the right reports through a gate that stops failed tests and differences. Then let six problems meet it: files of five computers that differ from SQL, tests that fail after build 3 and after build 4, an SQL report with wrong totals over right days, a file with a day in two rows that add up to it, and a file with fractions | The right reports passed. The six other runs failed, and their logs named the build and the problem. Readers still saw the snapshot of the run before, and all of its reports and files were right |
| Nothing left out | Compare the builds, files and tables of each run with its plan, and a digest of each raw row that a build has found with the text of the input, before anybody judges them | Every run held all of them once, and the tables of the single stories were those of their last build |

The checks never ask the project whether a report is right. [How the check judges](../../metrics/README.md#how-the-check-judges) lists the witnesses.

### When both reports agree and are wrong

Both reports read one definition. If the job is safe, they make every mistake of this definition together. In 29 of the 77 wrong combinations the comparison therefore finds nothing. The table shows what each unsafe choice does alone, and who notices it.

| Unsafe choice | SQL | File | Comparison of the reports | Tests of the project that fail |
| --- | --- | --- | --- | --- |
| Take the day from the session | right | wrong in Istanbul | names each number that differs | none |
| Append only days after the newest one | right | wrong after a late refund | names each number that differs | none |
| Book a refund on the day on which it arrives | wrong after a late refund | wrong | finds nothing | `refunds_stay_on_the_day_of_their_award` |
| Join each part of a refund | wrong after a refund in two parts | wrong | finds nothing | `cohorts_add_up` and `each_day_shows_its_awards` |
| Leave out awards that were taken back completely | wrong after a late refund | wrong | finds nothing | `cohorts_add_up`, `cohorts_start_with_the_first_award`, `each_day_shows_its_awards` and `refunds_stay_on_the_day_of_their_award` |

In 19 combinations an unsafe definition meets an unsafe job, and both reports are wrong and differ. A comparison therefore belongs together with questions about the source. The [warehouse stage](WAREHOUSE.md#when-both-builds-agree-and-are-wrong) had found the same about two builds.

## Review outcome

### Stage review by Codex

Codex CLI 0.172.0 with `gpt-6.3-astra` and `gpt-6.2-sol` reviewed the stage on 2026-12-31. Claude started the sessions and wrote their tasks. They ran on the same Mac, each in a fresh clone with a new Python 3.12 environment, and Codex could write only inside that clone.

| Reviewed revision | Verdict |
| --- | --- |
| `c2b03e3` | Fail, with four findings that block the stage and three that do not |
| `9cd825a` | Fail, with five findings that block the stage and five that do not |
| `d8f5e09` | No verdict. Codex reached its usage limit after three and a half minutes |
| `ce9813a` | Fail, with two findings that block the stage and four that do not |
| `59c8327` | No verdict. Codex reached its usage limit after five minutes. By then its acceptance check had passed, and all 27 runs had given the recorded output |

In the first two reviews all checks passed in real containers, and the output of every run was the recorded one. Codex worked out the cohorts with code of its own, for the recorded stories and the larger feeds, and for four feeds that it had written. SQL and the files of the safe design were right each time. The findings concern the checks, the gate and the page around it.

The first run of the check in the first review had stopped, because Docker did not confirm the removal of a container. At that time, experiments of the owner kept the computer busy. The second run passed.

These findings of the first review blocked the stage:

- The comparison added up the days of SQL and never read `cohort_total`, the table in which SQL reports its totals. A project with wrong totals named no difference, and passed the gate that should stop it. The comparison takes the totals from that table now, and a new test of the dbt project watches the points per player, which the file does not hold.
- The prediction on paper left out the points that are left. A job that wrote 0 for a day with −2 points passed all checks. The prediction holds every number and every total now, after each build and not only after the last one.
- Evidence without the 40 files of an unsafe design was accepted. A new check asks first whether each run holds all its builds, reports and files, and a digest of each raw row.
- The page added up the days of SQL as well, so it could have called a wrong total right. It shows and judges the totals that SQL reports now.

These findings of the second review blocked it:

- The prediction compared only the day of the month. Files with February instead of January passed all checks. It compares the whole date now.
- Nobody judged the reports and files after each build of the runs that a stopped run leaves to its readers. A program that showed the first file four times passed. All stories of all runs go through the same checks now.
- The gate accepted a file in which a day stood in two rows that add up to it, although the README forbids it. The comparison looks at each row of the file for itself now.
- The faulty model of the acceptance check came from a replacement of text, so a correct project that wrote `SUM` instead of `sum` was blamed. The faults are files of their own now.
- The check counted words in the last line of a log. It refused a correct program with other words, and accepted a message with a wrong number. The README now promises the exact sentences, and the check asks for them.

The other findings: edited evidence passed in some more ways, for example with an end before the beginning, some sentences of the page were not true for every choice, an empty value counted as zero in the SQL box, the picture took the choice of the form away, and some sentences in the README and in this record were wrong or too strong. Each broken program and each edit of the evidence that the reviews had tried is a test now.

The third review ended before a verdict, but the scripts for its experiments lay in its clone. Claude read them and ran them. They showed this:

- The gate published a file that said 0.4 where SQL said 0, because DuckDB rounds a number while it reads the file. It also published a second row for a day that held no numbers at all. Both happened in real containers. The supervisor compares the form of each line with the rules for the file now. Another form, an empty value or a day that is there twice ends the run.
- A program that showed the differences of the first file as those of the last one passed. No recorded run of a single story had held a difference. There are two such runs now, and the tables beside their builds must be those of the last build.
- Files whose lines end in CR passed the acceptance check, although the README does not allow them.
- Six more edits of the evidence were accepted, for example a date that does not exist, a failure with status 0, and runs without a commit.
- On a phone, only the colour marked the two wrong days in the picture. In the SQL box, an empty text counted as zero. A sentence said that nobody notices one mistake, while another one was noticed. The table showed only the first of two rows for a day.

### Closing review

On 2026-12-31, the owner of the repository decided not to wait for Codex, as in [stage S2](INGESTION.md#closing-review) and [stage S4](RELEASE.md#closing-review). Two Claude agents got the task of the third review for `5025b3a`, which holds the program and the checks of `c55f98b`: one for the acceptance text and the gate, and one for the checks, the evidence, the page and the documents. Neither of them had written any of the code. They belong to the same model family as the owner, so they do not replace Codex.

The first agent passed its half. All twelve checks passed in real containers, and all 23 runs gave the recorded output. With code of its own, the agent worked out the recorded reports of the safe design and 34 runs with feeds of its own. These had 269 builds and 1,345 files. 18 of the runs used the locked dbt outside Docker, and three used real containers. SQL, each file and its own numbers agreed after every build.

The second agent failed the stage. One finding blocked it: two checks compared files byte for byte, although the README lets the rows stand in any order. So they blamed a correct job that writes its rows from the last to the first. The tests had judged such projects with a part of the plan only. The checks compare rows now, and the tests judge every correct project with the whole plan, as the command does. Right projects in which the choice `session` changes nothing are still blamed, and the README names them.

The other findings of both agents did not block the stage:

- The gate published a day that begins one second late, because no test of the project looked at the awards of each day. `each_day_shows_its_awards` does. The tests take the table `refund` as given, so the gate can still publish a report if a refund is missing there or judged wrongly. The acceptance check notices that.
- The gate published a file that names `net_points` twice, with other numbers in the second column. It also accepted a blank before each quote and names of columns in capitals. The supervisor compares every line with the rules for the file now, before DuckDB reads it.
- Broken programs passed every check: one test that only warned, a supervisor that stopped for failed tests of the last build only, a reader that took 0.4 for 0 again, and a report that ended after 30 days. The plan holds a case for each of them now. An export that ends after 100 rows still passes, because no report is that long, and so does a supervisor that goes on after a failed job, because no job of the plan fails.
- The page said for 8 of the 128 combinations that a late refund never reaches the file, although it had changed a new row, and it called a cohort absent beside its own points. For 32 combinations it said that both reports show the same cohorts. For changed programs it overlooked a failed test, a fault that was set by hand, and a day whose points stay the same. These sentences are corrected in all three languages.
- Evidence from the year 2099 and a run from another recording were accepted. They are refused now. Some edits are still accepted: a commit that does not exist, another version of Python, another machine, more tests than the project has, another field in a row, and a run from another recording if the end of another run is moved as well. Somebody has to compute all digests again for that. A unit test refuses evidence of a changed checkout, and the site build does not.
- Six sentences in the README and in this record were wrong, for example the number of refunds that do not count and the list of changed files.

### Last reviews

When these findings were fixed, the usage limit of Codex had ended. So it reviewed `ce9813a` after all. All checks passed in real containers, and all 27 runs gave the recorded output. In a feed of its own, 497 rows of SQL and 2,485 rows of files were right. Two sentences of the README blocked the stage. It did not say that times have whole seconds, and a time with milliseconds ended a run. It also did not say that the last line of a file may stand without an end. Four more findings did not block:

- A program that lost every refund that arrives a month after it happened passed all checks. Two refunds of the larger feeds arrive almost two years late now.
- Two IDs could change places in the evidence, a run could come from a recording of the same day, and a stopped run could end with status 137. The ID and the times of all runs have to fit one recording now, without a pause of a minute, and the status has to be 1. Only runs that began within five seconds of each other can still change their IDs.
- In the run with the unsafe definition on five clocks, nobody compared the number of the build in the files.
- The page said that the points stay the same although the day was gone, and it showed only the first of two totals.

At the same time, three more Claude agents judged `ce9813a`, one for the program, one for the checks and one for the page and the documents. A fourth one repeated their 23 findings and tried to refute them. They passed the stage. All but a few details held, and none blocked it. The most important ones are fixed:

- The gate published a late refund on the day it arrives if only `net_points` had the mistake, points that were taken back from the wrong cohort of the right day, and rows for days without awards. Two tests of the project compare each cohort and day now.
- A definition that takes the day of London passed every check, because no award lay in summer. One pair of awards lies in July 2026 now.
- For changed programs, the page overlooked a failed test beside another problem, blamed the comparison for a wrong ratio, gave runs of several stories a verdict, and showed the later state of a refund. In the last build, two states had only a colour. The page also called cells of the table days. All sentences are corrected in three languages.

Codex then began to review `59c8327` and reached its usage limit again. Claude ran the scripts that it had left. In three feeds of its own with 30 builds, 5,970 rows of files were right, and so were the 223 files of the recorded safe runs. Three things came up:

- An export that left out every day after January 2026 passed all checks, because no award lay there. The pair of awards in summer lies in July 2026 now.
- The README said that every other form of a time ends the run. Not every one does, for example a month without its leading zero. The README says so now.
- A project with one more test that rightly fails for the unsafe designs is blamed, because the check knows which tests must fail. The README names that.

Then two more Claude agents judged `dbf33ae`, one for the program and the checks, and one for the page and the documents. A third one tried to refute what they had found. All three passed the stage. All checks passed in real containers, and all 27 runs gave the recorded output. With code of its own, the first agent worked out ten new feeds with 69 builds, and SQL and the files were right after each build. The second one compared what the page says about all 128 combinations with the raw rows, in three languages, and found no difference. Their twelve findings were true, and none of them blocked the stage:

- A row of SQL without any number was no difference, and no test of the project looked for it. So the gate published a cohort that does not exist. Two of the tests find such a row now.
- The check broke off at an empty number with an error of Python, and named no problem. It also blamed a right gate whose error is defined in another file.
- For changed programs, the page counted a day or a cohort twice if it stood in two rows, and it named a difference where the reconciliation finds none. In 17 of the 29 combinations in which both reports agree and are wrong, its lesson said that only the questions find the mistake, although another test finds it as well.
- The README and this record were wrong about the forms of a time that end a run, about the refunds that the gate overlooks, about the reviews of Codex and about the time that the check takes.

All of this is corrected after `dbf33ae`, with tests for the corrections of the code. The recorded evidence belongs to the corrected version.

Two more Claude agents judged these corrections at `ec4fe25`, one for the program and the checks, and one for the page and the documents. They started no containers. Both passed them. In 2,916 random small tables without a cohort of 0 players, the SQL tests of the project and the same questions in Python gave the same answers. In 1,500 changed pairs of reports, the page named the same days and cohorts as the comparison of the project. For all 128 combinations it says what it said before, apart from the corrected lesson. None of their seven findings blocked the stage. Three wrong sentences of this record, a missing test and the players that the page showed for a changed program are corrected. Two points about the checks stay as they are, because they change no verdict:

- If only a total is wrong, `every_wrong_report_is_noticed` complains as well, although the right test has failed. Its sentence then names the same test twice.
- For a cohort with 0 players, DuckDB divides to infinity or to no number. `ratios_come_from_the_totals` finds nothing there, but the comparison with the file does.

### Experiments of the owner

A script changed one place of the project at a time: names, numbers, conditions, joins, aggregates and whole lines of the SQL, and conditions, operators, constants and statements of the two programs. It gave 923 projects with another model, program or comparison, and 219 with another dbt test. 79 of them still pass. Each one was read, and none of them changes a report of these runs. The numbers belong to `c55f98b`, the version before the closing review. The variants change names of folders and files that nobody else reads, words of an error or a comment, what happens after a job has failed, whether a job opens the database for writing, how a staging table keeps a load that comes twice, a time that only an unsafe design uses, or a sum over a single row. Eight of them change the calendar of the warehouse. The stand-in for dbt has none, but a real container notices when it is missing.

`tests/test_metrics_checks.py` breaks the project in 100 ways, and the check that is meant to notice did so each time. A run that breaks off does not count as noticed. Sixteen more programs write a file that a careless reader would accept, or numbers that nobody can publish, and their runs have to end there. Sixteen projects that build the same reports in another way pass every check of the whole plan, for example one that finds the first award with a window, one that writes the columns and rows of the file in reverse order, and one that lets DuckDB write the file.

A second generator and a second judge, written apart from the first ones, tried 200 random histories with 753 builds, and five clocks exported each of them. The histories held awards in the first and last second of a day, awards with no points and with more than eight billion, refunds that came long before their award, refunds with two contents, and loads that were read again or left behind by a full refresh. No report was wrong. These runs used the stand-in for dbt. The first try lost some refunds, because their ID belonged to a surprise of the exercise. The README names these IDs now.

The unfinished review led to the question which cases no run holds at all. Programs that somebody might really write answered it:

- All awards of the larger feeds had been earned in January 2026. A definition that subtracts the days of two months passed, and so did one that leaves out older awards. Two pairs of awards lie at the end of a leap year and at the end of a February with 29 days now. The supervisor gives the warehouse a longer calendar for them.
- No cohort had ended below zero, so a ratio that stops at zero passed.
- The gate could look at the last of several files only. One of the stopped runs exports on five clocks now.
- No test of the dbt project said that a cohort has one row for each day. A definition with two equal rows would have passed the gate, because the file repeats them. `each_day_has_one_row` says it now.

These experiments had changed the check, the feeds and the project before the first review:

- No larger feed held a refund that differs from its first delivery by one second, a contradiction about the award in every feed, or a build that finds refunds and no award. The generator now adds all three.
- The calculation of the host stopped at an empty number instead of naming it as wrong.
- A run of one story also publishes its last report in tables of its own, and the check did not look at them. It now judges the report that readers keep after a failed run.
- The recorded designs break several conditions of one dbt test at once, so nobody would have missed one of them. `tests/test_metrics_lab.py` now asks each condition about small tables that are wrong in one way only.
- No recorded file holds a row twice, so nothing showed that the comparison would name it. `tests/test_metrics_reconcile.py` now shows it, and the run ends at such a file.

## Handoff

| Field | Value |
| --- | --- |
| Stage, owner and reviewer | S7. Owner: Claude (AI agent). Reviewer: Codex (AI agent) for the earlier versions, and other Claude agents for the closing review |
| Branch and base revision | `claude/zen-moser-3dd845`, based on `7f2d9a5` |
| New files | `metrics/`, `site/metrics*`, `tests/test_metrics_*`, `tests/metrics_*.py`, `docs/evidence/metrics.json` and this record |
| Changed files | `lakehouse/runner/server.py`, `scripts/build_site.py`, `scripts/pictures.py`, `.github/workflows/ci.yml`, `site/stops.js`, `site/scenes-labs.js`, `tests/site_smoke.py`, `tests/languages_smoke.py`, `tests/language_support.py`, `tests/browser_smoke.py`, `tests/design_smoke.py`, `tests/test_missions.py`, `site/lab-scene.js`, `site/delivery-nodes.js`, two README files, the design rules in `docs/DESIGN.md` and the build plan |
| Interfaces affected | The local runner gains `/api/metrics` routes. The map gains a stop after the lesson about growth, and that lesson now leads to it. The warehouse job of the CI also runs the acceptance check of this stage and its broken projects, and the gate job tests its local page. Two machines share the largest job now, because it had come close to its time limit. A picture can follow a lab that offers more choices than it can draw. No program of an earlier stage has changed, so its evidence stays valid |
| Reproduction | The command above. [Setup and environment](../../metrics/README.md#run-it) |
| Expected and observed results | The table above. [Recorded manifests](metrics.json) hold the code, input and output digests |
| Rollback | Revert the merge. The older runner ignores `.workspaces/projects/rewards-metrics/`, so delete that folder only if you no longer need it |
| Next action | S8 can measure its retrieval in the same way: one definition, two reports, and a witness that uses neither |

## Checks

These results belong to the final code of this change. The Python suite and the page tests need the browser bundle from [Run locally](../../README.md#run-locally).

| Check | Result |
| --- | --- |
| `python -m metrics.acceptance`, from a clean clone of `17cf83a` with its own environment | 12 of 12 passed, 27 runs recorded |
| `STUDIO_TEST_METRICS=1 python -m unittest discover -s tests -p 'test_metrics_*.py'` | 45 passed, with 100 broken projects, 16 whose runs have to end, and 16 harmless changes |
| `python -m unittest discover -s tests` | 398 tests without a failure. 41 of them were skipped, because they need Docker or dbt or belong to the slow tests above |
| `site_smoke.py`, the public pages in Chromium | 33 passed |
| `metrics_smoke.py`, `release_smoke.py`, `warehouse_smoke.py`, `ingestion_smoke.py` and `workspace_smoke.py`, the local pages in Chromium | 20, 12, 10, 13 and 11 passed |
| `browser_smoke.py`, `academy_smoke.py` and `consent_smoke.py` | 34, 13 and 1 passed |
| `design_smoke.py` and `languages_smoke.py`, all 40 stops and the labs in German and Turkish. The drawings and this lab also with DejaVu Sans, the wider font of GitHub Actions | 19 and 4 passed |
| `node --test` for page logic, planning formulas and design rules | 120 passed |
| The local page with the real runner and real containers: four designs, a definition that does not build, a changed definition and a reload | The page showed the expected verdict each time, and the reason of the failure. No container was left |
| GitHub Actions on Ubuntu 24.04 | The pull request shows the results of the last commit |

## Open gaps

- Codex has not passed the final code. It failed three earlier versions, the last one was `ce9813a`, and two more of its reviews ended at its usage limit without a verdict. Claude agents did the closing reviews. They belong to the same model family as the owner.
- Nobody but the owner of the stage has read what came after `ec4fe25`: a few words of the page for changed programs, two tests and this record. On GitHub, Codex read `83dd904` and had no finding, but there it only reads and runs nothing.
- No check kills a job or a build here. The [warehouse stage](WAREHOUSE.md) kills builds, and the [release stage](RELEASE.md) shows how files reach their readers without a part of them.
- The refunds are a third synthetic source. No earlier stage ingests them, so nothing checks their way into the warehouse.
- Reports in local days are not covered. They need a definition of their own, and in many places a day with 23 or 25 hours.
- The definition is a dbt view. The semantic layer of dbt, MetricFlow, is not part of the locked image.
- The larger feeds hold awards of eleven days, at most seven cohorts in one report and 17 rows. The check says that a report is right, not that it is cheap.
- The tests against broken projects replace dbt by a stand-in. It gave the output digests of the recorded containers, but it knows only the parts of dbt that this project uses.
- The checks notice only what their cases show. A new variant of a broken project may pass.
- Outside GitHub Actions, the acceptance check has only run on macOS with Docker Desktop.
- The recorded manifests name the commit that holds the code. The evidence itself was added in a later commit. A test and the site build refuse it if the project, the checks of this stage, the runner or the checks of the older stages have other digests by then.
