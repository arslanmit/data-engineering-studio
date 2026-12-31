# Cohort metrics

Report how many points each cohort of players has kept, once with SQL and once with an exported file. Refunds arrive late, days begin at midnight in UTC, and both reports still have to agree and be right. The metrics stand on the star schema of the [warehouse stage](../warehouse/README.md), whose dbt project runs here unchanged. All data is synthetic.

## Run it

You need Docker, Python 3.12 and the dbt image of the warehouse stage. From the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt
.venv/bin/python -m metrics.acceptance
```

The last command starts 27 containers, prints 12 checks and exits with status 1 if one of them fails. If a run is not complete, it names only that, because nobody can judge the rest. It took about three minutes here, and up to three containers with 512 MB each run at the same time. Add `--output <file>` to keep the evidence.

To choose surprises and designs yourself, build the site, start the [local runner](../lakehouse/runner/README.md) and open `/metrics.html`. The [public page](https://arslanmit.github.io/data-engineering-studio/metrics.html) replays the same choices from recorded runs.

The page creates the project `rewards-metrics`. Edit its files in `.workspaces/projects/rewards-metrics/source/`, for example `models/metrics/cohort_day.sql`, and run it again on the page or with `.venv/bin/python -m workspace_runner run rewards-metrics`. The project keeps its own copy of the program. Delete its folder to start again with the current one.

The surprises below are refunds with fixed IDs. [`choices.json`](project/choices.json) names them, and a run leaves out those that nobody has chosen. So give refunds of your own other IDs than R2 to R5.

## The metrics

| Word | Meaning |
| --- | --- |
| Day | A calendar day in UTC. Its first second belongs to it: 23:59:59 is the old day, 00:00:00 the new one |
| Cohort | The players whose first award was earned on the same day. A player stays in the cohort when this award is refunded later |
| Day number | The day of an award minus the day of the cohort, in calendar days and not in periods of 24 hours. The first day is day 0 |
| Refund | Takes back some or all points of one award. It belongs to the day of its award, whenever it happened and whenever it arrives |

[`cohort_day`](project/models/metrics/cohort_day.sql) has one row for each cohort and each day on which it earned awards. A day without awards has no row.

| Metric | Meaning |
| --- | --- |
| `players` | The players who earned an award on that day. On day 0 this is the size of the cohort. They must not be added up over several days |
| `awards`, `gross_points` | Their awards on that day, and the points of these awards |
| `refunded_points` | What refunds have taken back from these awards until now |
| `net_points` | What is left: `gross_points` minus `refunded_points` |
| `net_points_per_player` | All points that a cohort has left, divided by its size. Only [`cohort_total`](project/models/metrics/cohort_total.sql) has it, because the sums come first and the ratio last |

A refund changes points. It never changes the number of players or awards.

This definition answers one question: how much of what a cohort earned on a day has it kept? So a late refund changes a day that was reported long ago. Accounting often wants the opposite, because a closed period has to stay closed. That is another metric, and it needs another name.

## What happens in a run

| Build | Loads | What arrives |
| --- | --- | --- |
| 1 | 1 to 8 | Everything from the warehouse stage. Award D was earned on 4 January at 23:59:30 |
| 2 | 9 | Awards of 6 January, one of them in the first second of the day. One point of award F is taken back on the same day |
| 3 | 10 | Awards of 7 January. Five points of award H are taken back, in one part or in two |
| 4 | 11 | An award of 8 January, and the refund of award D, four days late |

After each build, a job of its own process exports the cohorts into a file, on a computer that may stand in another time zone. Then [`reconcile.sql`](project/reconcile.sql) compares the SQL report with the file, number by number: each day, and the totals that SQL reports itself with the sums of the file. With all surprises, these points are left:

| Cohort | Players | Day 0 | Day 1 | Day 2 | Day 4 | Total | Per player |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 January | 1 | 0 | | 6 | 2 | 8 | 8 |
| 5 January | 2 | 22 | 3 | 5 | | 30 | 15 |
| 7 January | 1 | 7 | | | | 7 | 7 |

Without the late refund, the cohort of 4 January would show 4 points on day 0, and 12 in total and per player. The other cohorts and days would stay as they are.

## Which design is right

| Surprise | What it does |
| --- | --- |
| `clock` | The export job runs on a computer in Istanbul, three hours ahead of UTC |
| `split_refund` | The refund of award H comes in two parts |
| `late_refund` | The refund of award D arrives when its day has long been exported |

| Decision | Safe | Unsafe, and what goes wrong |
| --- | --- | --- |
| `day` | `utc`: `cast(event_time as date)` | `session`: `cast(event_time at time zone 'UTC' as date)` names UTC, but it gives the day of the computer that asks. In Istanbul, award D belongs to 5 January, and the cohort of 4 January disappears from the file |
| `refunds` | `award_day`: add up the refunds of an award, then join them to it | `arrival_day` books a refund on the day on which it arrives. The total stays right, but day 0 keeps 4 points too many, and day 4 shows −2 |
| | | `join_first` joins every part of a refund to its award. Award H counts twice |
| | | `drop_award` leaves out awards that were taken back completely. Player 5 moves into the cohort of 6 January |
| `export` | `replace`: write every row again | `append` adds only days after the newest one in the file, so the file never hears of a refund for an older day |

The table says what each unsafe choice does alone. Together these are 16 designs and 8 combinations of surprises. 51 of the 128 combinations end right, and only the safe design does so with every surprise.

With `session` or `append` alone, only the file is wrong, and the reconciliation notices it. It says nothing about the three unsafe ways to count a refund: both reports read the same definition, so they make the same mistake and agree. That is so in 29 of the 77 wrong combinations. In 19 others an unsafe definition meets an unsafe job, so both reports are wrong and differ. Four [tests of the dbt project](project/tests/) notice each wrong SQL report of these combinations, because they compare the cohorts with the star schema. They take the table `refund` as given, so they do not notice a refund that is missing there, and not every refund that is judged wrongly. The acceptance check does.

## The file

The job writes a CSV file in UTF-8 without a byte order mark. Its first line names the columns `cohort_day`, `day_number`, `players`, `awards`, `gross_points`, `refunded_points`, `net_points` and `build`. The columns and the rows may come in any order, values may stand in quotes, and all lines end in LF or all in CRLF. Only the last line may stand without an end. Days are written as `2026-01-04`. All numbers are whole numbers in plain digits, with a minus sign if they are negative, and without a plus sign, a decimal point or a separator. −0 counts as 0. No value and no line is empty. No day of a cohort is there twice, not even in two rows that add up to it.

The [supervisor](project/main.py) compares the form of every line with these rules before DuckDB reads it. Otherwise DuckDB would turn 0.4 into 0 and an empty value into nothing, and overlook a second column with the same name. DuckDB itself then refuses a day that does not exist and a day that is there twice. Such a file ends the run, even without the gate below. The acceptance check reads each file again with a reader of its own.

`build` is the number of the build after which a row was computed. A row that nobody has written again shows its age this way, and the reconciliation does not compare it. Compare a file only with an SQL report of the same build.

The file holds neither the totals nor the ratio. Whoever needs them adds up the days and divides the sums. An average of ratios would answer no question.

## What the guarantee needs

- The guarantee of the [warehouse stage](../warehouse/README.md#what-the-guarantee-needs) holds. Above all, a load never changes, and a build that dies is repeated before anybody trusts the tables.
- Every award lies in one of the years 2024 to 2026. The warehouse stage itself knows only the days of January 2026, so the supervisor gives it a longer calendar.
- The points of a cohort add up to a number between −2^53 and 2^53, which is about nine quadrillion. Beyond that a ratio loses its last digits, and the test `ratios_come_from_the_totals` can stop a right report.
- A refund keeps its ID, and a repeated delivery changes only `ingested_at`. If an ID arrives with two contents, none of them counts. A refund without an award that counts waits, and starts to count when the award does. [`refund`](project/models/metrics/refund.sql) shows the state of each one.
- Each refund that counts takes at least one point back, and those of one award never add up to more than its points. Otherwise the test `refunds_fit_their_awards` fails.
- The job starts after a build has ended, and the next build waits for it.
- Every time in the raw rows is a UTC time in whole seconds and looks like `2026-01-04T23:59:30Z`. In `event_time`, `refunded_at` and the `ingested_at` of a refund, a fraction of a second, an offset like `+03:00` or a missing `Z` ends the run. Nobody checks each detail of this form, so a month without its leading zero passes.

## What a run publishes

| Dataset | Content |
| --- | --- |
| `builds`, `reports`, `exports` | The loads and the test results of each build, the load and a short digest of each raw row that lay ready for it, the SQL report after it, which refunds it counts, and each exported file byte for byte with its differences |
| `cohort_day`, `cohort_total`, `refund` | The SQL report after the last build. Only a run of one story has these three and the next one, and the page starts such runs |
| `differences` | What the reconciliation says about the last file. No row means that both reports agree on every day and in every total. The points per player are not compared, because the file does not hold them. The test `ratios_come_from_the_totals` watches them. The comparison goes number by number, so a total that SQL reports twice is no difference, and a row of SQL without any number is none either. The test `unique` finds the first one, and the tests of the days and the ratios find the second one |

Nothing in them depends on the clock of your computer, so two runs with the same choices publish the same digest. The tests of the project only warn, because the exercise wants to show wrong results. Set `stop_on_failed_test` in `parameters.json`, and a run that fails a test or whose reports differ publishes nothing. Its program then exits with status 1, and its log ends with one of the first two sentences, behind the name of the error. The third one comes with every setting, if a file breaks the rules above. The first one names all tests that have failed, in alphabetical order. If several files differ, the second one adds up their numbers. A program that reads the log can rely on these sentences:

```text
Build 4 is not published, because it failed refunds_stay_on_the_day_of_their_award.
Build 4 is not published, because the file and the SQL report differ in 4 numbers.
The reports after build 4 cannot be read.
```

## How the check judges

The check never asks the project whether a report is right. First it makes sure that every build, every report and every file is there, so that nothing passes because nobody has looked. Then it has other witnesses:

- [`reconcile.py`](reconcile.py) works out the cohorts from the raw pages and refunds in plain Python. It uses no SQL and no library that knows time zones. The UTC day of a moment is the beginning of its text.
- The [ingestion stage](../ingestion/README.md) counts awards and points from the same pages with its own SQL.
- The [supervisor](project/main.py) publishes every exported file as it is, and the host reads it with a CSV reader of its own.
- `on_paper()` in [`acceptance.py`](acceptance.py) says what SQL and the file must show after each build in each of the 128 combinations, day by day and in total. It is written from the tables above.
- [Larger feeds](larger_feed.py) bring more than 60 refunds that count and at least 17 that do not, in nine builds that skip loads, come back for them, repeat others and start again. Awards stand in the last and in the first second of a day, in UTC and on four other clocks. Two of these days are the last one of a leap year and a 29 February, and one pair lies at midnight in London in July 2026. Two refunds arrive almost two years after they happened. One player earns awards for more than a year. One cohort has nothing left at the end, and another one ends below zero.
- Six problems meet `stop_on_failed_test`, and none of them may be published. The files of five computers differ from SQL, or tests fail, once after build 3 and once after build 4. The other three are faults that no choice of the exercise has: [a model](project/designs/gross_total.sql) that reports wrong totals over right days, [a job](project/designs/split_row.py) that writes a day in two rows, and [a job](project/designs/half_point.py) that writes fractions.
- Two runs tell a single unsafe story each, as the page does. Between them, every choice takes another value than in the run before a problem. The tables beside the builds must be those of the last build.
- The unsafe definition runs on five clocks as well. Each file then shows the days of its own computer, so the clocks really differ, and the safe files are equal in spite of them.

`tests/test_metrics_checks.py` breaks the project in many ways and requires the matching check to notice. It also builds the same reports in other correct ways, and with the whole plan every check must still pass then. These tests replace dbt by a [small stand-in](../tests/metrics_builds.py). `tests/test_metrics_lab.py` compares its output with the recorded containers, and asks each of the seven SQL tests of this stage about small tables that are wrong in one way only.

## Change it

The page shows its evidence beside this source, so a test and the site build reject evidence of other code. After a change here, in `warehouse/`, in `ingestion/` or in `workspace_runner/`, record the evidence again:

```sh
.venv/bin/python -m metrics.acceptance --output docs/evidence/metrics.json
```

| Tests | Cover |
| --- | --- |
| `tests/test_metrics_reconcile.py` | The calculation, the CSV reader, the comparison of the project, and the difficult cases in the larger feeds |
| `tests/test_metrics_checks.py` | The acceptance checks against broken and harmless projects, without Docker and dbt. Set `STUDIO_TEST_METRICS=1`. With `STUDIO_TEST_PART=1/2` they judge only one half of the projects |
| `tests/test_metrics_lab.py` | The exercise, its API, the tests of the dbt project and the recorded evidence |
| `tests/test_metrics_story.mjs` | What the page says about each recorded choice and about changed programs, in each language |
| `tests/metrics_smoke.py` | The local page in Chromium. Build the browser bundle first |

## Limits

- No check kills a job or a build here. The [warehouse stage](../warehouse/README.md) kills builds, and the [release stage](../release/README.md) shows how to publish files so that no reader sees a part.
- The check knows one time zone for reports, which is UTC. A report in local days would need a definition of its own, and in many places a day with 23 or 25 hours.
- The refunds are a third synthetic source. No earlier stage ingests them.
- The definition lives in a dbt view. dbt also has a semantic layer, which keeps metrics in YAML and lets MetricFlow write the SQL. The locked image of the warehouse stage does not contain MetricFlow.
- A cohort that is younger than another one has had fewer days to earn points. Compare totals only for the same day numbers.
- The feeds are small. The check says that a report is right, not that it is cheap.
- The check blames every project in which the choice `session` changes nothing, although its cohorts are right, because it misses a mistake that it has predicted. Examples are a job that names the time zone of its session, a model that casts the time without the macro `day_of` or takes the day from `date_key`, and a table instead of the view `cohort_day`. It also blames a project with one more test that fails for the unsafe designs, because it knows exactly which tests must fail.
- The checks try many cases, but not all. A mistake that shows in none of them passes, for example an export that ends after 100 rows.
