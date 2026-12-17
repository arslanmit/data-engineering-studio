# Academy lab guide

Open [Academy](https://arslanmit.github.io/data-engineering-studio/learn.html) and select a stage in **Data flow**. Each lesson has a concept, an implementation example and an engineering decision. Make a prediction, inspect the result, and try a second problem under a 90-second clock. **Present** offers 3, 10 and 30 minute routes. Short routes start with the three core labs and end at the incident simulator.

## Code playground

Use the repository root with Python 3.12 and the dependencies from the [local setup](../../README.md#run-locally). For the combined runner, use macOS or Linux with Java 17, sbt and Terraform 1.11.4 or a later 1.x release.

- **Scala**. Edit a synthetic event in a scratch JSONL file. Try level 1, 999, 1000 and the string "6". Run `bash scala/demo.sh packets path/to/sample.jsonl`. Trace a lost acknowledgment with `bash scala/demo.sh replay`. The [contract](../../scala/src/main/scala/studio/PacketContract.scala) checks the whole packet. The browser simulates only the editable level token and displays precomputed decisions for the seven fixed packets.
- **Terraform**. Try changing the worker count in a disposable copy of the [example inputs](../../infra/examples/tuned.tfvars). Follow the [isolated plan and apply exercise](../../infra/README.md). Compare lag and cost before and after the change. The browser reads the eight simulated traffic results. The CLI runs real Terraform with a built-in resource and local state.
- **Python and SQL**. Start `python -m web.server --sql-lab`. Open the local [SQL editor](http://127.0.0.1:18765/sql-lab) and [Python predicate editor](http://127.0.0.1:18765/python-lab). Try a repeated transaction with a conflicting amount and explain which invariant should block publication.
- **CI/CD**. Toggle required checks in the browser to predict whether a release can proceed. Compare the result to the actual [workflow](../../.github/workflows/ci.yml).

Run `python3 scripts/academy_check.py` with your virtual environment active. Import `demo-output/academy-checks.json` under **Local code tests**. The SQL indicator combines the SQL and Python exercise suites. This self-report records the most recent test run in your browser. Personal challenge results measure first-attempt success, hints, passes and review needs separately. Clearing browser storage removes these records. The public answer key supports self-study. Use a private session for individual assessment.

## Decision map

| Mission | Apply the lesson |
| --- | --- |
| Purchase Replay | Group transactions by ID. Explain the impact on ROAS, experiment exposure and lifetime value. |
| Corrupted Packets | Compare typed Scala and Python decisions before quarantine. |
| Traffic Storm | Set a worker budget with Terraform and evaluate partition skew and lag. |
| Frozen Pipeline | Restore a checkpoint. Discuss replay, Docker image provenance and schema compatibility. |
| Missing Revenue | Reconcile an Airflow interval in DuckDB. Discuss warehouse cost and a safe backfill. |
| Ultimate Incident | Explain the feature-serving path, CI gates and AI review. Restore each failed control in [Failure Lab](https://arslanmit.github.io/data-engineering-studio/learn.html?lesson=capstone). |

The six missions use distinct fixtures. Their counts describe separate exercises. The public architecture shows design discussions for Kafka, Spark, Redis, dbt, Snowflake, containers and AI. The page uses browser decisions and synthetic build results. It sends no practice answers or imported test files to an API.

## Delivery

The main release requires Python/Chromium, Airflow, Scala and Terraform jobs on the same SHA. Pages runs as a reusable workflow. The publish job receives Pages and OIDC permissions and verifies the public revision after deployment. A pull request cannot deploy. Use the [run history](https://github.com/arslanmit/data-engineering-studio/actions/workflows/ci.yml) to inspect each job.

For a controlled exercise dispatch Portfolio CI on main with `rehearse_failure=true`. The rehearsal intentionally expects seven accepted packets. The validator accepts two. Expect a failed Python check and a skipped release. Run again with the option off. Compare the published `revision.txt` to the passing commit. To roll back a regression, review a revert of the faulty change, run the same gates on the new main commit and verify the restored behavior.

## Local evidence

On 16 December 2026 the Java 17 Scala suite passed eight tests. The packet validator matched all seven Python decisions. Replay held the checkpoint at -1 on failed acknowledgment and advanced to 2 on retry, counting two sales worth 998 cents. This test models one partition in memory.

Five Terraform tests passed with 1.11.4 and 1.17.3. The initial profile left 600 events queued at 12 cost units. The balanced profile drained at second 9 at 24 units, then reached an empty plan and empty state after destruction. The combined check also passed four SQL and three Python exercise tests.

Local Chromium verified guided feedback, retry, a scored challenge, timeout, persistent progress, sample import, an offline switch to Turkish and responsive layouts at 320, 390, 768 and 1366 pixels. All thirteen lessons exposed matching question keys in both languages. The simulated incident released 2,095 cents across five sales and withheld totals when an hour was missing.

## Hosted release exercise

Both runs below used [the same public commit](https://github.com/arslanmit/data-engineering-studio/commit/be93766c1714f0820c86d31bf5fc154a45f85df5) on 16 December 2026. Compare the jobs in the two runs to see why the second run could not replace the first deployment.

| Run | Expected and observed |
| --- | --- |
| [Normal push](https://github.com/arslanmit/data-engineering-studio/actions/runs/49815339486) | All four checks passed before the Pages build. The publish job checked the public SHA. |
| [Deliberate failure](https://github.com/arslanmit/data-engineering-studio/actions/runs/49815370967/job/153484494747) | At 14:08:50 UTC the rehearsal expected seven valid packets and found two. The Python job failed as designed. Scala, Terraform and Airflow passed. The [release job was skipped](https://github.com/arslanmit/data-engineering-studio/actions/runs/49815370967). |

The hosted [Scala job](https://github.com/arslanmit/data-engineering-studio/actions/runs/49815339486/job/153482994741) confirmed exact parity. The [Terraform job](https://github.com/arslanmit/data-engineering-studio/actions/runs/49815339486/job/153482995979) confirmed the five tests and the traffic outputs. The [Python and Chromium job](https://github.com/arslanmit/data-engineering-studio/actions/runs/49815339486/job/153482995505) passed 73 Python tests and all browser suites, including four Academy tests.

At 14:09 UTC, a separate Chromium session verified the deployed Academy at 320, 390, 768 and 1366 pixels. Changing worker count and routing cleared the synthetic queue. Withdrawing the recovered hour blocked the incident KPI in both languages. All three presentation timers started, and the local checks file imported successfully. After the failed rehearsal the published revision still matched the successful push.

## SQL grain comparison

The SQL lesson's Implement tab compares three read-only SQLite queries on two synthetic fixtures. It displays the SQL, returned rows and query total. On the purchase fixture, the raw deliveries total 1,497 cents, grouping by price returns 499 cents, and grouping by transaction ID returns 998 cents. The second fixture returns 1,197 cents by transaction ID. The build executes these queries with the existing local Playground engine. A Chromium regression verified the comparison offline and preserved the strategy during a language switch.

## Streaming partition comparison

The streaming lesson displays worker assignments and peak and final lag per partition from the existing synthetic traffic trace. Six Academy Chromium tests passed locally. The streaming regression confirmed 600 remaining events with one skewed worker and zero with two balanced workers. Switching to Turkish preserved the selected scenario.

## Hourly backfill comparison

The Airflow and Data Quality lessons expose the four hourly reconciliation results from the synthetic Missing Revenue fixture. Auditing leaves the KPI blocked. Restoring from original rows that match the manifest releases four sales and 1,696 cents. A missing or mismatched source withholds totals. Seven local Academy Chromium tests passed, including preservation of the selected source on language change.

## Warehouse reconciliation comparison

The Snowflake and DuckDB lesson compares synthetic warehouse rows with the existing transaction-level purchase fixture. Matching rows reconcile at 998 cents. An omitted transaction lowers the sample warehouse total to 499 cents. Substituting a transaction ID keeps the total at 998 cents while the full ID comparison flags two differences. All eight local Academy Chromium tests passed.

## Campaign ROAS comparison

The Gaming Analytics lesson calculates ROAS in the browser using selectable synthetic campaign spend and the existing SQL purchase totals. At 10 USD spend, verified revenue gives 99.8% and raw deliveries give 149.7%. Zero spend leaves ROAS undefined. All nine local Academy Chromium tests passed, including the Turkish result and 320 px layout.

## Feature availability and freshness

The System Design lesson simulates four UTC decision times for a fictional player. A feature is eligible only after both its event and availability timestamps. The default offer applies when no feature is available or when its event is more than 30 minutes old. At 10:25 the late event is excluded despite its 10:20 event time. At 10:50 that feature is available and exactly 30 minutes old. All ten local Academy Chromium tests passed.

## Governed analyst tool decisions

The AI and MCP lesson simulates three tool requests. Its policy allows reading a verified aggregate, denies reading the restricted raw table, and holds publication until human approval. The decision record exposes the status and reason for each request. Eleven local Academy Chromium tests passed, including the denied request after approval, Turkish switching and 320 px layout.

## Image provenance and rollback

The Docker, Git and GHCR lesson simulates a rollback decision. A mutable tag leaves provenance unverified. A verified digest still requires schema compatibility. The compatible case is eligible for a rehearsal. The decision record shows both checks. Twelve local Academy Chromium tests passed, including all three outcomes and Turkish state preservation at 320 px.

## Presenter route and overtime

The Presenter shows the current stop and route length. If the presenter opens a lesson outside the route, an explicit return action resumes the last visited stop while keeping the original clock. A previous-stop action supports revisiting an earlier topic. When the allotted time expires, the clock shows overtime and the route remains available. The twelve-test local Academy Chromium suite passed, including a simulated clock advance.

The presenter clock can pause during a question and resume from the same point. The Chromium suite verified that advancing the clock by 20 seconds during a pause did not reduce the remaining presentation time.

Before starting a presentation, expand the 3-, 10-, or 30-minute outline to review its ordered topics. Chromium verified four, seven and thirteen stops respectively and confirmed that expanding an outline did not start the timer. All twelve Academy tests passed locally.

During a presentation, expand the route topic selector to jump directly to another stop. The selector stays open, marks the active topic, and keeps the original timer. The local twelve-test Chromium suite verified jumping from Scala to CI/CD in the three-minute route.

Finishing a presentation shows elapsed active time and the number of distinct route topics visited. Starting another route clears the previous summary. The local twelve-test Chromium suite verified the completion summary and a fresh ten-minute route.

The summary also lists skipped route topics with links to their Learn view. Thirteen local Academy Chromium tests passed. The new regression skipped Terraform and CI/CD, verified both links in Turkish, and opened Terraform in Learn mode at 320 px.
