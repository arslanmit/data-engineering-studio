# Ümit Arslan Data Engineering Studio

[Technical Interview Simulator & Live Coding Assessment Center](https://arslanmit.github.io/data-engineering-studio/interview.html) · Start a 15-minute Scala, Terraform and CI/CD round or choose 30, 45, 60 or 90 minutes. Select topics after choosing a duration. One deadline covers the round. Pick one of four levels for 13 discussion topics. Five debugging tasks are shared across levels. Use the follow-up button after writing an English answer, then defend the trade-off on the embedded whiteboard.

Public practice runs SQL against a visible DuckDB WASM fixture. For additional checks open `/interview.html` through the [local runner](lakehouse/runner/README.md). Spark Scala and Python use isolated containers. SQL uses DuckDB. Terraform variables and CI policy are checked against local release cases without provisioning infrastructure or deploying. Cases are omitted from the public bundle. This open-source practice environment is unsuitable for proctored exams.

Finish to save a report and seven-day practice plan in this browser. Follow-ups use rules and scoring uses English terms and writing cues. These estimates can miss paraphrases or reward incorrect claims. Recordings require permission and stay in IndexedDB (five minutes or 12 MiB per question). Save recordings separately from JSON and export the board before leaving. Reloading loses an unfinished round. Clear history removes reports and audio for this origin.

[Start a blank interview whiteboard](https://arslanmit.github.io/data-engineering-studio/whiteboard.html) or open `/whiteboard.html` locally. Capture the brief, set traffic and retention, then drag or click services to place them. Use **Connect** and select the source followed by the destination. Rename arrows to describe the payload. Move cards with the arrow keys or Shift + arrow keys.

The board supports 20 components. Capacity estimates use workload assumptions. Review prompts inspect directed analytics paths and exclude control links from data reachability. Discuss other constraints explicitly in the decision notes. Use **Save JSON** before navigating away, **Open JSON** to resume and **Print / PDF** for a landscape handout. Design data stays in the browser until you export it.

### Simulate your own architecture

Connect an Event source to downstream components or use **Try a sample** on an empty board. Choose **Run simulation** or **Step +1s**. Increase peak load to 2×, select Spark, and choose **Fail component**. Predict whether a restart alone clears its backlog. Select **Recover** and compare the queue at 2×, 1× and 0× (drain). Expand the telemetry panel for exact counts and incident history.

This browser model runs on the drawn graph. Load and component limits are temporary simulation inputs. JSON saves the design and workload, excluding runtime overrides. [Model assumptions and reproducible exercise](docs/evidence/WHITEBOARD-FLOW.md).

[Play the execution simulator](https://arslanmit.github.io/data-engineering-studio/simulator.html) or open `/simulator.html` locally. Follow synthetic event `evt-042` through Scala validation, Kafka ownership changes and Spark checkpoint recovery. The lineage view connects independent examples for teaching. It does not trace production traffic.

Choose a technology for normal playback, failure and recovery, or a guided interview. In interview mode the timeline stops at the incident. Predict the next safe action, then reveal recovery. Terraform models local state. CI/CD shows parallel checks and release eligibility. Use the speed selector (0.5× to 4×), timeline, arrow keys and Presenter view. Reduced motion suppresses transitions. Recorded lab evidence is linked separately from the scripted clock.

[Open interactive technical diagrams](https://arslanmit.github.io/data-engineering-studio/technical.html) or visit local `/technical.html`. Select a numbered step or use the left and right arrows to inspect its code and evidence. Predict the failure response before expanding the answer.

| Walkthrough | Interview question |
| --- | --- |
| [Terraform](https://arslanmit.github.io/data-engineering-studio/technical.html#terraform) | When should a worker count fail validation? |
| [Scala](https://arslanmit.github.io/data-engineering-studio/technical.html#scala) | Which records enter quarantine and why? |
| [Kafka](https://arslanmit.github.io/data-engineering-studio/technical.html#kafka) | How do three partitions move between consumers? |
| [Spark](https://arslanmit.github.io/data-engineering-studio/technical.html#spark) | What survives a driver restart? |
| [CI/CD](https://arslanmit.github.io/data-engineering-studio/technical.html#ci) | Why can a passing pull request skip deployment? |

The Kafka and Spark panels replay isolated measurements from [the resilience capture](docs/evidence/resilience.json). The forced Spark stop used a separate synthetic file stream. Other scenario controls illustrate expected outcomes without running jobs or modifying infrastructure.

[Explore the visual portfolio](https://arslanmit.github.io/data-engineering-studio/atlas.html) · [Download the seven-page PDF](docs/Studio-Portfolio.pdf)

Follow the diagrams from a duplicate purchase through revenue verification, analytics, streaming recovery, operations and deployment. The SQL workbench charts matching results alongside the raw table. Run `.venv/bin/python scripts/export_atlas.py` with Playwright Chromium installed to refresh the handout. The local guide is at `/atlas.html`. Local Academy and Mission Lab links open the public site.

An independent portfolio for exploring how fictional game events become product decisions. [Open the public portfolio and play Purchase Replay](https://arslanmit.github.io/data-engineering-studio/).

[Open Advanced SQL](https://arslanmit.github.io/data-engineering-studio/analytics.html) or use [local analytics](http://127.0.0.1:18765/analytics). Run 11 gaming exercises on synthetic data in DuckDB, inspect actual query plans, practice timed interviews and [explore the star schema](https://arslanmit.github.io/data-engineering-studio/modeling.html). With uv installed, run `bash analytics_dbt/check.sh` to reproduce [profile history, incremental repair and contracts](analytics_dbt/README.md). See [test evidence](docs/evidence/ANALYTICS-LAB.md).

[Open the Academy](https://arslanmit.github.io/data-engineering-studio/learn.html) to investigate synthetic incidents, try a 90-second challenge or present a 3, 10 or 30 minute walkthrough. Start with [Scala](scala/README.md), [Terraform](infra/README.md) and the [release workflow](.github/workflows/ci.yml). The [lab guide](docs/evidence/ACADEMY.md) covers all thirteen lessons and local code checks.

**Data Odyssey / Purchase Replay** asks which of three deliveries count as sales. Select the records, check the result, and inspect the SQL that turns $14.97 in raw deliveries into $9.98 in verified revenue.

**Data Odyssey / Traffic Storm** asks whether consumer capacity or partition routing is blocking recovery. Compare the lag per partition and the fictional resource budget for the same traffic trace.

**Data Odyssey / Corrupted Packets** asks which of seven synthetic deliveries should reach analytics. Inspect each JSONL row, run the local Python validator, and compare accepted and quarantined records.

**Data Odyssey / Frozen Pipeline** reopens a durable SQLite ledger after an interrupted acknowledgement. Choose a restart point, inspect replayed and missing IDs, and verify that duplicates never increase revenue.

**Data Odyssey / Missing Revenue** checks four expected hours against an archived source, restores two rows only if their full digest matches, and blocks the revenue KPI when the archive is unavailable or altered.

**Data Odyssey / Ultimate Incident** combines queue pressure, malformed payloads, and a lost acknowledgement. Change capacity, quarantine, and replay settings, then compare the four independent release checks.

## Learn with pictures

[Open the map](https://arslanmit.github.io/data-engineering-studio/). It has seven stations from the first event to the finished design, and 40 stops: 13 lessons, 6 missions and 21 labs. Every stop starts with a question. Guess first, then the picture opens and shows what really happens, with the recorded or computed numbers of this project. English, German and Turkish. The browser remembers your progress and brings wrong guesses back on another day. Nothing leaves your device.

The [design rules](docs/DESIGN.md) keep every page visual, consistent, friendly and instructive. Tests check them on each stop, and a broken rule blocks the release. Read them before you change a page.

## Run locally

Use Python 3.12 and Node.js with npm. The npm steps bundle DuckDB-Wasm for the analytics editor and static site. Other local labs can run independently.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix browser_sql --ignore-scripts
npm --prefix browser_sql run build
.venv/bin/python -m web.server
```

Open [the local Studio](http://127.0.0.1:18765). Use `--port 18766` if the default port is occupied. It opens with Purchase Replay, one of six missions, and the tabs lead to the others. Each mission asks a question first. After your guess you choose, run the pipeline on your computer, and the picture shows what it did. [The map](http://127.0.0.1:18765/map) shows your way through the stops that run here. Stops with an arrow are on the public site, where the browser keeps another progress.

Choose English, German or Turkish at the right end of the bar. The server listens on loopback and recalculates the fixed, synthetic fixture in a temporary Parquet file on each run.

## Architecture Studio

[Design a gaming data platform](https://arslanmit.github.io/data-engineering-studio/architecture.html) or open [local Studio](http://127.0.0.1:18765/architecture). Start with ten million daily players. Save a design and change the processing strategy, retention or recovery assumptions. Compare partition counts, Spark sizing and partial monthly costs. Presenter view hides the setup panel. Engineering notes connect the model to the existing labs. Try eight timed interview questions.

[Model assumptions and demonstration guide](docs/evidence/ARCHITECTURE-STUDIO.md) · [Calculation tests](tests/test_sizing.mjs)

## Advanced Streaming Resilience & Failure Engineering Lab

[Explore the six incidents](https://arslanmit.github.io/data-engineering-studio/resilience.html) or open [local Studio](http://127.0.0.1:18765/resilience). Follow a Kafka group from one member to two and back, inspect Spark driver termination and checkpoint recovery, then compare late events, schema handling, routing trials and leader failover. Choose a stage to inspect P50/P95/P99. All six chapters replay recorded results from an isolated three-broker workflow.

[Evidence and limits](docs/evidence/RESILIENCE-LAB.md) · [Hosted run](https://github.com/arslanmit/data-engineering-studio/actions/runs/50530263048) · [Measured data](docs/evidence/resilience.json)

## Distributed Streaming & Performance Engineering Lab

[Compare Kafka routing and Spark recovery](https://arslanmit.github.io/data-engineering-studio/streaming.html) or open [the same evidence in local Studio](http://127.0.0.1:18765/streaming). Select the skewed baseline or balanced routing, move through the checkpoint timeline and inspect the Scala implementation. The lab displays a recorded hosted-runner measurement. Page views never start compute.

[Method and results](docs/evidence/STREAMING-LAB.md) · [Scala benchmark](streaming/bench/src/main/scala/StreamingBench.scala) · [Terraform](streaming/infra/main.tf) · [CI workflow](.github/workflows/streaming.yml)

## Observability & Data Engineering Operations Lab

[Explore the public Operations Lab](https://arslanmit.github.io/data-engineering-studio/operations.html) or [run a new local measurement](http://127.0.0.1:18765/operations) after starting Studio. Pages displays a timestamped build capture. Local Studio measures a fresh synthetic SQLite workload. The two interactive incidents use a separate modeled clock.

Try the upstream stall first. Advance until the freshness alarm fires. Why is consumer lag still zero? Switch to the slow consumer, compare arrival rate with processing capacity and check whether clearing the queue immediately clears the latency alert.

```sh
.venv/bin/python -m pipeline.operations
```

[Metric definitions, test evidence and interview guide](docs/evidence/OPERATIONS-LAB.md)

## Failure Recovery & Data Reliability Lab

[Run a local experiment](http://127.0.0.1:18765/reliability) after starting Studio, or [explore the recorded results on Pages](https://arslanmit.github.io/data-engineering-studio/reliability.html). Choose a late event, a missing hour or damaged Parquet. Predict whether the event count should change before running the recovery. Inspect the gate that stopped publication and the retry that checked for duplicate effects.

Each local experiment uses a fresh temporary synthetic source and Bronze archive. Pages serves build-time results from the same Python scenarios. [Walkthrough and verification](docs/evidence/RELIABILITY-LAB.md)

## Reproduce the calculation

```sh
.venv/bin/python -m pipeline.purchases
.venv/bin/python -m unittest discover -s tests -v
```

Use `--output-dir demo-output` to keep the Parquet file for inspection. Choose a new directory for each run. The fixture and full report use USD cents.

Replay the Traffic Storm simulation without a browser.

```sh
.venv/bin/python -m pipeline.traffic --workers 2 --routing balanced
```

The simulator models one owner per partition and checks that every synthetic arrival is processed or still queued. Cost units are fictional consumer-seconds.

Run the Corrupted Packets validator and retain its two outputs in a new directory.

```sh
.venv/bin/python -m pipeline.packets --output-dir packet-output
```

The command prints one decision per source line. The accepted file contains parsed events. The quarantine file preserves the original rejected payload, source line, and reason.

Compare the recovery strategies from the CLI.

```sh
.venv/bin/python -m pipeline.recovery --restore committed
.venv/bin/python -m pipeline.recovery --restore beginning
.venv/bin/python -m pipeline.recovery --restore optimistic
```

Each run creates an isolated ledger, commits three deliveries, interrupts before acknowledging the third, and opens a new database connection. The verified revenue remains unavailable when any expected ID is missing.

Compare the Missing Revenue audit and backfill outcomes from the CLI.

```sh
.venv/bin/python -m pipeline.revenue --archive available
.venv/bin/python -m pipeline.revenue --archive available --recover
.venv/bin/python -m pipeline.revenue --archive unavailable --recover
.venv/bin/python -m pipeline.revenue --archive mismatch --recover
```

The backfill works on a local copy in memory. A verified zero-sale hour remains distinguishable from incomplete coverage. When every hour passes, DuckDB calculates revenue from the resulting records.

Reproduce a verified Ultimate Incident recovery or a deliberately incomplete one.

```sh
.venv/bin/python -m pipeline.incident --workers 2 --routing balanced --policy quarantine --restore committed
.venv/bin/python -m pipeline.incident --workers 2 --routing balanced --policy discard --restore committed
```

The model traces seven payloads through a 1,680-delivery workload. The validator accounts for rejected packets, SQLite persists replay receipts, and DuckDB calculates revenue only when the reconstructed sales match the expected source digest. The public decision additionally requires the capacity, cost, and accounting checks.

## Run the local synthetic stream

Start a producer and a consumer in separate terminals. Both commands run until interrupted.

```sh
.venv/bin/python -m pipeline.synthetic --db demo-output/synthetic.sqlite3 produce --size 12 --interval-ms 1000
.venv/bin/python -m pipeline.synthetic --db demo-output/synthetic.sqlite3 consume --size 100 --interval-ms 1000 --batches 0
```

Inspect produced and processed counts, lag, checkpoint, and synthetic purchase revenue from a third terminal.

```sh
.venv/bin/python -m pipeline.synthetic --db demo-output/synthetic.sqlite3 status
```

Use `produce --batches 2` for a bounded run. Use the same SQLite path to resume across process restarts. The file contains both the synthetic event history and its consumer checkpoint. Treat it as a local growing file and monitor disk space during long runs. See the [synthetic stream verification](docs/evidence/SYNTHETIC-STREAM.md).

## Exercise local visitor consent

```sh
.venv/bin/python -m pipeline.visitor
```

The command uses a disposable SQLite store and one fictional visitor event. It demonstrates explicit consent, replay across a database reopen, conflicting replay, and withdrawal. The current local policy accepts only post-consent captures, uses a 24-hour grant, and supports `--retention after_processing`, `--retention 24h` (default), and `--retention 7d` in the demo. For a persistent visitor database, run `python -m pipeline.visitor --purge-db path/to/visitors.sqlite3` to enforce timed expiry. Processing acknowledgement removes raw payloads for the first policy; unacknowledged payloads expire after 24 hours when purged. [Visitor intake verification](docs/evidence/VISITOR-INTAKE.md)

## Preview the static portfolio

```sh
python3 -m pip install -r requirements.txt
npm ci --prefix browser_sql --ignore-scripts
npm --prefix browser_sql run build
python3 scripts/build_site.py --output _site
python3 -m http.server 18791 --bind 127.0.0.1 --directory _site
```

The static site presents all six local missions and their verification records. Purchase Replay runs in the browser from the same synthetic fixture as the local app. The [Mission Lab](https://arslanmit.github.io/data-engineering-studio/missions.html) lets visitors compare build-time Python results for Traffic Storm, Corrupted Packets, Frozen Pipeline, Missing Revenue, and Ultimate Incident. The local app supports running the pipeline on demand.

## Browser tests and CI

```sh
.venv/bin/python -m pip install -r requirements-ci.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest discover -s tests -p browser_smoke.py -v
.venv/bin/python -m unittest discover -s tests -p site_smoke.py -v
.venv/bin/python -m unittest discover -s tests -p academy_smoke.py -v
node --test tests/test_design_rules.mjs
.venv/bin/python -m unittest discover -s tests -p design_smoke.py -v
.venv/bin/python -m unittest discover -s tests -p languages_smoke.py -v
```

The [Portfolio CI workflow](https://github.com/arslanmit/data-engineering-studio/actions/workflows/ci.yml) runs the data and Chromium tests on Ubuntu 24.04 for pushes and pull requests to `main`. The browser tests start a loopback server on a free port and exercise all six missions. They check English, German and Turkish rendering at four widths before and after the guess, compare each picture with the choice and the run beside it, and validate the main acceptance and refusal paths. The last three commands check the [design rules](docs/DESIGN.md) on all 40 stops and look for English words in the labs that speak German and Turkish.

Main releases depend on seven passing jobs for the same commit. The Pages workflow builds the static artifact and checks its public revision and Academy entry point. Pull requests only run checks. See [release verification and rollback](docs/evidence/ACADEMY.md#delivery).

## Project status

Six playable missions are available locally. The [build plan](docs/BUILD-PLAN.md) covers the rest of the portfolio and the acceptance gates. See the [Purchase Replay evidence](docs/evidence/PURCHASE-REPLAY.md), [Traffic Storm evidence](docs/evidence/TRAFFIC-STORM.md), [Corrupted Packets evidence](docs/evidence/CORRUPTED-PACKETS.md), [Frozen Pipeline evidence](docs/evidence/FROZEN-PIPELINE.md),, [Missing Revenue evidence](docs/evidence/MISSING-REVENUE.md), and [Ultimate Incident evidence](docs/evidence/ULTIMATE-INCIDENT.md).

For periodic local visitor cleanup, run `python -m pipeline.visitor --purge-db FILE --interval-seconds 300`. The foreground process sweeps immediately and then every five minutes until stopped.

## Local browser consent lab

Run `.venv/bin/python -m web.server --visitor-db demo-output/visitors.sqlite3` and open [the consent lab](http://127.0.0.1:18765/consent). Choose retention, opt in, send the fictional sample and withdraw consent. The consent endpoints are disabled unless the visitor database is explicitly configured. [Verification](docs/evidence/VISITOR-INTAKE.md#browser-consent-lab)

## Local SQL Playground

Run `.venv/bin/python -m web.server --sql-lab` and open [SQL Playground](http://127.0.0.1:18765/sql-lab). Edit the starter query and check whether it returns one row per purchase across two synthetic fixtures. [Verification](docs/evidence/SQL-PLAYGROUND.md)

## Local Python script runner

Start Docker, fetch the pinned Python 3.12 image once, then enable the loopback script runner.

```sh
.venv/bin/python -c 'from web.script_runner import IMAGE; print(IMAGE)' | xargs docker pull
.venv/bin/python -m web.server --sql-lab --python-scripts --port 18771
```

Open [Python Scripts](http://127.0.0.1:18771/python-script-lab). Each submission runs in a fresh non-root container with a read-only root filesystem, temporary scratch space, no external network and no host mounts. The editor accepts up to 8 KiB of source and displays up to 16 KiB of combined output. Scripts use the standard library, inline input and temporary files. The runner stops scripts after five seconds. GitHub Pages hosts the static Academy. The script runner serves loopback only. [Verification](docs/evidence/SQL-PLAYGROUND.md#isolated-python-scripts)

## Private Python assessment

Create a JSON file outside the checkout with 1 to 128 `[value, expectedBoolean]` pairs. Keep its permissions restricted to the presenter. The existing validation exercise accepts levels that are integers from 1 to 999. Use synthetic boundary and interior cases consistent with that rule.

```sh
.venv/bin/python -m web.server --port 18772 \
  --interview-key-file /absolute/private/new-presenter.key \
  --python-private-tests /absolute/private/python-cases.json
```

Open [Private Python assessment](http://127.0.0.1:18772/python-interview) on the presenter device, enter the generated key, and paste the candidate's bounded `validate(level, is_integer)` function. The API returns a single pass/fail Boolean and supports the loopback presenter role. The distinct script runner remains available for general Python practice. [Verification](docs/evidence/SQL-PLAYGROUND.md#private-python-assessment)

## Presenter View

Run `.venv/bin/python -m web.server --presenter` and open [Presenter View](http://127.0.0.1:18765/presenter). Select a three-, ten-, or thirty-minute route and use the timer. Challenge Mode hides expected results for opened exercise links. [Verification](docs/evidence/PRESENTER-VIEW.md)

For a local guest proposal rehearsal, run `mkdir -p demo-output` then `.venv/bin/python -m web.server --interview-key-file demo-output/presenter.key`. Use a new file path on subsequent starts. Enter the key only in Presenter View, create an invite, and open the guest link in a separate browser profile. The invitation expires after 15 minutes. [Guest rehearsal evidence](docs/evidence/PRESENTER-VIEW.md#local-guest-proposal-rehearsal)

To rehearse guest access on a trusted LAN, add `--guest-lan-host LAN_IPV4` to the interview command. Use a private IPv4 address assigned to the presenter Mac. Guest links use that address and the presenter port by default. Open Presenter View via `127.0.0.1`. [LAN verification and limits](docs/evidence/PRESENTER-VIEW.md#guest-only-lan-preview)

## Remote Scala and Terraform exercises

This opt-in loopback gateway uses the authenticated GitHub CLI to dispatch fixed exercises on this public repository's standard Ubuntu runner. A repository-scoped GitHub credential with Actions write access can start and cancel runs. Enter the local presenter key in the remote exercise panel. Guests cannot dispatch, inspect or cancel a run through the LAN listener.

```sh
studio_session=$(mktemp -d)
.venv/bin/python -m web.server --port 18773 --remote-exercises \
  --interview-key-file "$studio_session/presenter.key"
```

Open [Remote exercises](http://127.0.0.1:18773/remote-exercises). Select Scala or Terraform, start the run and use **Refresh status** to see the result. **Cancel run** sends a cancellation request. Refresh again to confirm completion and cleanup. The local server tracks its latest run in memory. Save its GitHub run link before stopping the server if you need to follow it afterward.

The workflow executes only the checked-in exercises from public `main`, using synthetic fixtures and an isolated workspace. Scala and Terraform have 240-second and 60-second execution deadlines respectively. Terraform uses local state. The workflow removes the scratch workspace on exit and the panel reports whether that step succeeded. GitHub job logs are public.

## Archive a closed synthetic hour

Run `.venv/bin/python -m pipeline.bronze --source demo-output/synthetic.sqlite3 --root demo-output/bronze --hour YYYY-MM-DDTHH:00Z` with a closed UTC hour containing synthetic events. The archive validates the source against Parquet and leaves mismatched partitions unchanged. [Verification](docs/evidence/SYNTHETIC-BRONZE.md)

Run `.venv/bin/python -m pipeline.bronze_report --root demo-output/bronze --start START_UTC --end END_UTC` to calculate verified KPIs from a contiguous range. The end hour is exclusive. If any required partition fails validation, the command exits without publishing totals.

To inspect a verified range in the local browser, start `.venv/bin/python -m web.server --bronze-root demo-output/bronze` and open [Bronze KPIs](http://127.0.0.1:18765/bronze). Enter UTC hours. The end is exclusive. [Dashboard verification](docs/evidence/SYNTHETIC-BRONZE.md#local-browser-dashboard)

Use `.venv/bin/python -m pipeline.bronze_schedule --source demo-output/synthetic.sqlite3 --root demo-output/bronze --lookback 2 --interval-seconds 300` for periodic foreground Bronze sweeps. [Test evidence](docs/evidence/SYNTHETIC-BRONZE.md#periodic-local-bronze-archive)

## Optional Airflow orchestration

The independent synthetic archive has an hourly Airflow DAG and disposable tests for manual and automatically scheduled runs. [Setup and DagRun evidence](orchestration/README.md)

### Databricks streaming exercise

Open [Whiteboard](site/whiteboard.html) on an empty canvas and choose **Databricks example**. Trace Kafka → Databricks → Delta tables → BI. Lower the processing limit, fail the component and compare recovery at the original and reduced limits. Expand the lab for a PySpark notebook example. In [Architecture Studio](site/architecture.html), switch **Spark platform** to Databricks to compare designs. All rates are illustrative. No workspace connection, checkpoint writes or DBU charges occur in the browser.

### [Databricks Lakehouse Engineering Lab](https://arslanmit.github.io/data-engineering-studio/lakehouse.html)

1. In the browser, interrupt the second purchase batch after Silver, query the stale Gold and replay. Compare snapshots with the time travel selector. The timeline is simulated. The editable SQL cell runs real DuckDB on synthetic snapshot tables. The two-minute challenge checks the current result, not the query strategy.
2. [Run Spark and Delta locally](lakehouse/local/README.md) for a separate revisioned points exercise with disposable checkpoints, a forced failure and a restart.
3. [Inspect the workspace template](lakehouse/workspace/README.md) for the game coins exercise. CI validates Terraform with a mocked provider and checks notebook sources. Workspace execution and charges are outside the browser and CI.

### [Spark Performance Notebook](https://arslanmit.github.io/data-engineering-studio/notebook.html)

- Run DuckDB SQL in the browser or [start the local runner](lakehouse/runner/README.md) for Spark SQL, PySpark, Scala and private SQL checks. Shift + Enter executes the current cell. Each Spark cell starts a new network-isolated container. Copy your work before closing the tab.
- Use the animated DAG to reason about skew, salting, adaptive execution, join selection and cache reuse. The diagram simulates scheduling.
- Compare [captured Spark measurements](lakehouse/performance/evidence.json) and [reproduce the benchmark](lakehouse/performance/README.md). CI reruns the experiment independently. The published record stays tied to the original local machine.
- The optional [Scala notebook](lakehouse/workspace/notebooks/performance.scala) is provisioned by the Terraform template for manual use. No hosted benchmark has been run.

### [Reproducible Workspace](https://arslanmit.github.io/data-engineering-studio/workspace.html)

Change a deduplication key, cancel a run while its output file is open, and confirm that readers still see the last complete snapshot. Compare sorted digests across different file layouts. The public page replays recorded runs. The [local runner](lakehouse/runner/README.md) starts real containers and can also restore a project. [Design, manifest and acceptance check](workspace_runner/README.md).

### [Fault-Tolerant Ingestion](https://arslanmit.github.io/data-engineering-studio/ingestion.html)

Copy a paged HTTP feed into a database while the service answers 429, sends a page twice and the worker is killed between saving the data and the cursor. Choose the cursor order and the deduplication key, predict the result, and follow the service, the worker and the database step by step. Edit the incremental SQL and run it in the browser. The public page replays recorded runs. The [local runner](lakehouse/runner/README.md) starts real containers. [Design, guarantee and acceptance check](ingestion/README.md).

### [Warehouse Backfill](https://arslanmit.github.io/data-engineering-studio/warehouse.html)

Turn the ingested pages into a small star schema with dbt. The scheduler skips three loads, and they bring an award from the day before, a contradiction and a move that happened earlier. Choose how a build writes awards and how a player's versions are kept, predict the result, and follow each build on a timeline. Compare the backfill with a full refresh, then ask the warehouse with your own SQL in the browser. The public page replays recorded runs. The [local runner](lakehouse/runner/README.md) runs dbt in real containers. [Models, guarantee and acceptance check](warehouse/README.md).

### [Release Gate](https://arslanmit.github.io/data-engineering-studio/release.html)

Release the warehouse tables window by window while loads are missing, somebody changes an approved artifact and a process dies in the middle of the switch. Choose four safe or unsafe decisions, predict what readers will see, and follow the tasks, the artifacts, the ledger and the pointer scene by scene. Compare what a kill at every point leaves behind with one pointer and with copied tables. Change the artifact yourself, and the browser computes the digests that the checks compare. The public page replays recorded runs. The [local runner](lakehouse/runner/README.md) starts real containers. [Design, guarantee and acceptance check](release/README.md).

### [Disposable Cluster](https://arslanmit.github.io/data-engineering-studio/cluster.html)

Build production and staging with Terraform in a real Kubernetes cluster that exists for one run only. Then something happens to staging: somebody builds it with the state of production, steals the key of its worker, stops the worker after two awards, or tears it down with an empty state. Choose the design, predict what production and the ledger will show, and follow the rooms, the states and the worker step by step. The rights of the deployer are measured and not guessed: the audit log of the API shows that each of them is used and that nothing else is missing. The public page replays recorded runs. The [local runner](lakehouse/runner/README.md) builds a real cluster in Docker and removes it afterwards. [Definitions, guarantee and acceptance check](cluster/README.md).

### [Cohort Metrics](https://arslanmit.github.io/data-engineering-studio/metrics.html)

Report how many points each cohort of players has kept, once with SQL and once with an exported CSV file. A refund arrives four days late, another one comes in two parts, and the export runs on a computer in Istanbul while days begin at midnight in UTC. Choose the surprises and three decisions, predict which report is right, and compare both after every build. In 29 of the 128 combinations, both reports agree and are wrong, so the page also shows which question would have noticed it. Then change the definition yourself, and the browser checks every day of it. The public page replays recorded runs. The [local runner](lakehouse/runner/README.md) runs dbt in real containers. [Definition, guarantee and acceptance check](metrics/README.md).

### [Spark Execution Studio](https://arslanmit.github.io/data-engineering-studio/execution.html)

Trace six measured comparisons from Spark UI jobs down to stage dependencies, partitions and individual event-log tasks. [Reproduce with a loopback Spark UI](lakehouse/execution/README.md). The hosted explorer reads recorded telemetry. [Incident tests](lakehouse/incidents/README.md) run only in disposable environments.

In the [notebook](https://arslanmit.github.io/data-engineering-studio/notebook.html), append the shared example and run selected cells using the [local runner](lakehouse/runner/README.md). One request shares one SparkSession for up to six cells. Scala runs as a separate batch. Each subsequent request starts clean. Save locally replaces one browser-local copy. Import and export support Jupyter v4 code cells up to 1 MiB and 60 cells. Outputs and Markdown are omitted. Review imported code before running it. The timed Spark debugging exercises use local randomized fixtures and grade output rather than implementation style.

### [Scala, Terraform & CI/CD Engineering Studio](https://arslanmit.github.io/data-engineering-studio/delivery.html)

Start with four synthetic deliveries. Two distinct eight-point awards count separately. A retry of the same event does not. The tested Scala 3 release project produces two players and 25 points. Terraform checks thresholds, creates local manifests in separate state directories, repairs staging drift and destroys both exercises. A temporary file release tests digest approval, rejected changes, failed health checks and rollback.

Run `bash delivery/check.sh` from the root with Java 17, sbt, Python 3 and Terraform 1.11.4+. This is also part of the Scala CI job. See [Scala](scala/README.md), [Terraform](infra/release/README.md) and the [captured rehearsal](delivery/evidence.json).

Open `/delivery.html` through the [loopback notebook runner](lakehouse/runner/README.md) for Spark Scala 2.13 execution, private grading and a real Terraform plan from three validated literal tfvars. The browser cannot apply infrastructure. Pages provides editable examples, source, recorded results and an animated simulation. Approval decisions in the simulation and synthetic digest fixtures do not approve real GitHub deployments.
