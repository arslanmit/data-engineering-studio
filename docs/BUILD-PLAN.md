# Build plan

The [approved portfolio plan](https://chatgpt.com/space/page_1a4f4388cb088191b6807e73fbfef19f) defines the scope. See the [detailed acceptance gates](https://chatgpt.com/space/page_a80bae2da03c8191b93dc5733491d19d).

| Stage | Deliverable |
| --- | --- |
| S0 | Inventory and provenance |
| S1 | Publication, privacy, and license review |
| S2 | Independent repository and module boundaries |
| S3 | Local event processing and analytical models |
| S4 | Public portfolio and accessible interface |
| S5 | Data Odyssey and six missions |
| S6 | Continuous synthetic events and optional visitor events |
| S7 | SQL and Python playground and evaluation |
| S8 | Replay, resilience, and data governance |
| S9 | Private presenter controls and interview access |
| S10 | Isolated hybrid deployment |
| S11 | Performance, quality, and security evidence |
| S12 | Public release and external verification |

The initial repository contains newly authored material. The first delivery is a fictional purchase mission with validated events and a reproducible SQL calculation. Record observed results as each gate passes. Estimate infrastructure costs before any billable operation.

## Academy delivery track

The [Academy](https://arslanmit.github.io/data-engineering-studio/learn.html) connects S3–S7 and S9–S12. Track each milestone with [executable evidence](evidence/ACADEMY.md). Existing stage gates still require their own evidence.

| Priority | Exercise | Acceptance |
| --- | --- | --- |
| P0 | Scala and data contracts | Compile and test on Java 17, match all seven Python decisions, recover a lost acknowledgment without duplicate revenue. |
| P0 | Terraform and resource planning | Validate typed inputs, show a local create and update, feed outputs to Traffic Storm, reach a no-change plan and destroy the fixture. |
| P0 | CI/CD and release safety | Gate Pages on eight jobs, show a failed data check blocking release, then verify the public SHA and browser behavior. |
| P1 | Transformation and operations | Practice Python/SQL/dbt, streaming, Airflow, warehouse reconciliation and quality using existing synthetic missions. |
| P1 | Design and decisions | Explain feature freshness, governed AI, game metrics and image provenance. Combine eight decisions in the revenue incident. |

Each topic has Understand, Implement and Engineer views, guided feedback and an independent timed question. Personal progress and imported local checks are separate from release evidence. The architecture explorer distinguishes design topics from runnable fixtures. Live distributed services, private grading and dedicated deployment identities retain their separate acceptance gates.

## Visual learning track · 2026-12-25

Goal: whoever opens the studio wants to stay, and understands more by seeing than by reading. The [design rules](DESIGN.md) are binding for every page. `tests/test_design_rules.mjs`, `tests/design_smoke.py` and `tests/languages_smoke.py` check them in the job `test`, so a broken rule blocks the release.

- [x] One map with seven stations and 41 stops, one bar, one place on the map and one way to the next stop on every page.
- [x] A picture with a question for each lesson, mission and lab. Recorded numbers come from `scripts/pictures.py`, and a test compares the numbers in the questions with the data.
- [x] Progress, question of the day and repeated wrong guesses, stored in the browser only.
- [x] Charts that hid their point: routing in the Traffic Storm lesson, bars without a size in the Streaming Lab, and queues that were scaled to their own peak in the Operations Lab and on the whiteboard.
- [x] Twins for the fixed headings and paragraphs of the labs in the other languages.
- [x] Buttons, results and generated texts in the other languages in ten labs: Ingestion, Execution simulator, Spark Explorer, Spark Notebook, Lakehouse, Architecture, Operations, Streaming, Resilience and Reliability. A test walks through each of them and looks for English words that are left.
- [x] German as a third language beside English and Turkish. A rule lists every text that lacks one of them, and the [design rules](DESIGN.md#add-a-language) say how to add a language.
- [ ] The same for the other ten labs: Workspace, SQL & dbt, dbt model explorer, Warehouse, Delivery, Release Gate, Technical diagrams, Whiteboard, Interview Center and Portfolio Atlas. Their strip says that they are in English, and the list `ENGLISH` in `site/stops.js` names them. The names and the evidence of the Technical diagrams have their twins already, because the simulator shows them too, and `site/runner-words.js` has those of the local server. Two of the ten need a decision first: the Interview Center trains answers in English, and the atlas is an English document for print.
- [x] Pictures inside the six missions of the local Studio. A guess opens the choices, a new choice takes the picture back to its beginning, and the real run on the computer plays it. The local Studio has the bar and the map as well, and a progress of its own.

A new page or lab, for example for the stages S5 to S8 below, starts with its stop, its question and its picture.

## System design interview simulator

[Architecture Studio](evidence/ARCHITECTURE-STUDIO.md) provides three gaming workloads, editable capacity and cost inputs, AWS and GCP diagrams, recovery target checks, design comparison, ten engineering notes, timed challenges and a presenter view. Public and local browser checks cover the simulator. Formula tests run in Portfolio CI. Existing Academy, Kafka, Spark, Airflow, Terraform, warehouse and release evidence remain separate from scenario assumptions. Cloud provisioning, provider pricing validation and production capacity sign-off remain outside this simulator.

## Scope and architecture

Data Odyssey is an original fictional game with Quick Play, six missions, Career Mode, and Sandbox. The Studio connects player engagement, game economy, and marketing questions to business decisions through Visual, Actual Code, and Full Pipeline views. The Playground supports SQL and Python. The public interface supports English, German and Turkish. The private Presenter View offers short and extended interview routes and a switchable Challenge Mode. A guest proposes a scenario and the presenter controls execution.

Browser play and local analytics work independently. Opted-in events flow through a bounded gateway to an isolated Mac mini environment. A separate continuous synthetic generator writes source-labeled events. Kafka and Scala validate, Spark processes, Redis serves fast views, and Bronze Parquet feeds Airflow-orchestrated DuckDB and dbt. Snowflake, Terraform, and remote execution are optional profiles. Cloud costs are estimated before use. Public deployment and local execution are separate deliverables.

Keep visitor streaming off by default. Replay opted-in events within 24 hours with stable IDs. Offer deletion after processing, 24 hours, or seven days for raw visitor events. Preserve synthetic history and verified anonymous aggregates without age-based expiry. Report deletion completion only after verification. Track archive growth separately.

## Acceptance gates

| Stage | Depends on | Pass condition and evidence |
| --- | --- | --- |
| S0 | Repository created | Inventory code, assets, data, licenses, and reuse candidates. Record source, owner, disposition, and excluded categories in a private review record. |
| S1 | S0 | No credentials, private records, employer assets, or interview answers in the publication candidate. Record provenance, license terms, and reviewed scan results. |
| S2 | S1 | Clean clone runs documented commands. Record commit, dependency versions, and isolation between web, pipeline, and tests. |
| S3 | S2 | Synthetic input traverses the local pipeline. Compare IDs and totals across stages. Reject malformed events and fail closed when event coverage is incomplete. Save commands, hashes, and outputs. |
| S4 | S2 | Verify English, German and Turkish routes, keyboard and touch navigation, four screen widths, and source and freshness labels. Save screenshots and interaction results. |
| S5 | S3, S4 | Verify duplicate purchases, traffic surge, malformed events, stalled processing, missing revenue, and combined incident. Save expected and actual results for every mission and solution path. |
| S6 | S3, S5 | Observe generator activity without visitors, verify opt-in delivery and event source labels, and record producer and processing counts. |
| S7 | S4, S5 | Verify SQL and Python against known fixtures. Verify cancellation, limits, and role separation for hidden tests. Store environment, input version, and test report. |
| S8 | S6, S7 | Exercise lost acknowledgment, expiry, restart, and consent withdrawal. Compare event IDs, resulting KPIs, and deletion evidence. |
| S9 | S7, S8 | Verify guest and presenter roles on two devices. Guest can propose a scenario. Only the presenter starts protected runs. Verify challenge controls and private note isolation. |
| S10 | S6, S8, S9 | Verify independent public deployment, browser fallback, reconnection, and isolated Mac mini consumption. Capture source and freshness labels and connection evidence. |
| S11 | S3–S10 | Isolated load and recovery test. Report throughput, sample counts, per-stage P50/P95/P99, consumer lag, and error rate. Compare before and after baseline and record quality and security results. |
| S12 | S11 | Confirm clean clone, public documentation, remote CI, deployed site, and remote commit equality. Record public links and release evidence. |

## Operations evidence for S11

The [Operations Lab](evidence/OPERATIONS-LAB.md) measures a bounded SQLite producer and checkpointed consumer. The lab records freshness, lag, throughput, error rate and stage latency percentiles. Separate simulations cover upstream silence and insufficient consumer capacity, including alerts, target attainment, diagnosis and recovery. Pages publishes a build capture. Local Studio can repeat the measurement.

[Distributed Streaming Lab](evidence/STREAMING-LAB.md) adds a measured two-route comparison on an isolated hosted VM. Both cases verified 600 unique Kafka IDs through Spark checkpoint restart, a separate audit group, per-stage latency, backlog and sink reconciliation. The balanced run had lower end-to-end P95 and lower restart throughput. Terraform tracks the local workload contract and the release build validates the saved evidence.

[Advanced resilience evidence](evidence/RESILIENCE-LAB.md) covers three co-located Kafka brokers, leader failure, consumer join and leave, producer sequence state, JSON evolution and dead letters. Separate Spark file streams verify SIGKILL after commit and event-time watermarks. After two warm-ups the measured ABBA trials showed lower throughput and higher P95 for balanced routing in both pairs. The earlier single comparison remains available for context.

S11 remains open for sustained multi-host capacity, process death during a pending sink commit, forced producer transport retries and timing under multiple independent hosts. Single-VM tests do not establish live capacity or contractual compliance.

## Delivery order and evidence

Begin with one purchase mission. Two separate transactions of 499 cents and one replay must yield 1,497 cents before deduplication and 998 cents after, with two unique IDs. Add the remaining missions and infrastructure only after this slice passes its own controls. Treat the initial public repository as the planning publication and S12 as the verified product release.

Record UTC time, commit, fixture version or hash, environment, command, expected result, actual result, and status for each acceptance run. Keep private evidence outside the public repository. Distinguish a simulated outcome from a measured pipeline result. If original source data is missing, record the gap and preserve quality checks.

## Current implementation

The first Purchase Replay mission runs locally through JSONL, Bronze Parquet, DuckDB, and the browser. It covers a subset of S2–S5. Traffic Storm adds an isolated partition and consumer simulation. Corrupted Packets adds strict JSON/schema validation and separate accepted and quarantine artifacts. Frozen Pipeline adds durable checkpoint recovery, idempotent replay, and a revenue completeness gate. Missing Revenue adds an hourly manifest, original-only backfill and a completeness gate. Ultimate Incident joins workload tracing, quarantine, replay, and independent revenue reconciliation. All six initial local missions now run in the browser. The public portfolio includes browser-side Purchase Replay and a Mission Lab for five additional missions. The lab compares synthetic Python results generated during the static build and links to all six evidence records. [Public deployment evidence](evidence/PUBLIC-SITE.md). S6 now has a local continuous synthetic producer and checkpointed consumer. [Synthetic stream evidence](evidence/SYNTHETIC-STREAM.md). S6 also has a local visitor intake library and CLI demonstration with explicit consent, replay protection, and a separate store. [Visitor intake evidence](evidence/VISITOR-INTAKE.md). All three retention choices now work in the local store. [Visitor retention evidence](evidence/VISITOR-RETENTION.md). Additional solution modes, browser consent and hosted visitor ingestion, the distributed pipeline, and hosted backend execution are pending their acceptance gates. Remote CI for the local portfolio is verified on GitHub Actions. [Portfolio CI evidence](evidence/PORTFOLIO-CI.md). [Purchase Replay evidence](evidence/PURCHASE-REPLAY.md) · [Traffic Storm evidence](evidence/TRAFFIC-STORM.md) · [Corrupted Packets evidence](evidence/CORRUPTED-PACKETS.md) · [Frozen Pipeline evidence](evidence/FROZEN-PIPELINE.md) · [Missing Revenue evidence](evidence/MISSING-REVENUE.md) · [Ultimate Incident evidence](evidence/ULTIMATE-INCIDENT.md)

S7 has a local opt-in SQL Playground for Purchase Replay. A local Python predicate exercise has also been verified. An additional SQL exercise covers replay detection. The opt-in loopback Docker runner accepts Python scripts with bounded resources. The loopback presenter can grade the validation function against a private fixture. The loopback presenter can dispatch fixed Scala and Terraform exercises to GitHub-hosted runners. Remote grading remains open. [SQL Playground evidence](evidence/SQL-PLAYGROUND.md)

S9 has an opt-in local Presenter View with timed demo routes and Challenge Mode. Local presenter and guest proposal roles are verified in separate browser contexts. An opt-in guest-only LAN listener has been verified from the host. Fixed remote exercise dispatch, cancellation, deadlines and scratch cleanup were verified. Separate physical-device verification and remote grading remain open. [Presenter evidence](evidence/PRESENTER-VIEW.md)

The isolated synthetic stream can now archive populated closed UTC hours to verified local Bronze Parquet. Scheduling and live warehouse parity remain open. [Synthetic Bronze evidence](evidence/SYNTHETIC-BRONZE.md)

Local Bronze range reporting now verifies manifests, contiguous coverage, and unique event IDs before producing DuckDB KPIs. [Evidence](evidence/SYNTHETIC-BRONZE.md#verified-range-kpi)

Verified Bronze range KPIs are available through an opt-in local dashboard with a CSV export that verifies the range again at download time. [Browser evidence](evidence/SYNTHETIC-BRONZE.md#local-browser-dashboard)

An opt-in local foreground Bronze worker now rechecks a bounded window of closed hours and reports incomplete coverage. The optional Airflow DAG has passed isolated manual DagRun checks for creation, retry and missing coverage. Two consecutive scheduled UTC intervals passed source-to-Parquet row comparisons and hourly and combined DuckDB KPI checks. Long-running operation and live integration remain open. [Airflow evidence](../orchestration/README.md)

The [Failure Recovery & Data Reliability Lab](evidence/RELIABILITY-LAB.md) exercises late data, missing coverage and checksum failure in disposable two-hour archives. The lab automatically isolates stale or corrupt output, backfills from SQLite, reconciles DuckDB results and repeats the repair to verify idempotency. Local Studio runs and static replays are separate. Live automated quarantine remains outside this lab.

## Advanced SQL, Data Modeling & Analytics Engineering Lab · 2026-12-20

- [x] Local and static DuckDB editor, plans and optimization, window functions, sessions, cohorts, funnel, active players, monetization, experiments, churn, segments and economy.
- [x] Timed practice, automatic result comparison, hints, solutions and Presenter view.
- [x] dbt star schema, Type 1 and 2 dimensions, incremental merges, late keys, snapshot, macros, tests, enforced contract and lineage. [Reproduction and evidence](evidence/ANALYTICS-LAB.md).
- Release gate per revision: verify the CI and Pages jobs and match the deployed revision.txt to the pushed commit. Local evidence alone cannot close this gate.

## Visual portfolio · 2026-12-20

- [x] Bilingual homepage flow, seven diagram chapters and [A4 handout](Studio-Portfolio.pdf).
- [x] Show query-based summaries for all 11 verified exercises and preserve detailed output. Tested with a 360 px browser and checked that a wrong answer clears the previous chart.
- [x] Local Chromium static smoke suite passed nine tests including revenue reconciliation and chapter links. Check CI and the public revision separately for each release.

## Diagram review · 2026-12-20

Use [C4 notation guidance](https://c4model.com/diagrams/notation) for scope and directional labels. Keep control actions outside data paths, and show logical dimension keys separately from build dependencies. The portfolio mixes explanatory diagrams and charts rather than claiming formal C4 conformance.

Use [ONS bar chart guidance](https://service-manual.ons.gov.uk/data-visualisation/chart-types/bar-charts) for zero baselines and [W3C complex image guidance](https://www.w3.org/WAI/tutorials/images/complex/) for text equivalents. Preserve the raw SQL table. Review mobile, desktop and all seven print pages after layout changes.

## Interactive technical diagrams · 2026-12-20

- [x] Five walkthroughs with 23 selectable steps, code, evidence links, hypothetical faults and recovery prompts. Available on the local server and static site.
- [x] Recorded Kafka group membership and separate Spark file-stream termination. Terraform validation, Scala replay and CI release choices are illustrations.
- [x] Chromium checked repository excerpts, links to evidence files, keyboard navigation, recovery answers, scenarios and Presenter view at the project subpath. The layout was checked at widths 320, 768 and 1366. Reproduce with `.venv/bin/python -m unittest discover -s tests -p site_smoke.py -k technical -v` after the README setup.

## Animated Data Flow & Interactive Execution Simulator · 2026-12-20

- [x] Ten scripted timelines with 52 frames across Scala, Kafka, Spark, Terraform and CI/CD. A composite walkthrough connects the three normal event-processing examples using evt-042.
- [x] Transport, speed, fault pauses, guided interview reveal, Presenter view, source excerpts, highlighted Scala lines, execution history and separate evidence links.
- [x] Chromium tested all five interview stops and recoveries locally. The static test covers normal and incident steps, interview locks, responsive layouts and the technical diagram link. Run `.venv/bin/python -m unittest discover -s tests -p site_smoke.py -k execution_simulator -v` after the README setup.
- Scope: the player changes browser state only. No live fault injection, remote code execution or measured duration is implied.

## System design interview whiteboard · 2026-12-20

- [x] Start blank, record the brief, place up to 20 components, draw directed connections, edit labels, undo or redo graph changes and present the design.
- [x] Recalculate modeled throughput, partition and Spark sizing, and retained lake bytes. Flag missing paths and review checkpoints. Inputs and diagrams remain local to the browser.
- [x] Reopen exported JSON, preserve the current drawing on invalid imports, and print an A4 landscape handout with connection labels. The five-node sample printed on two pages.
- Verification: run `node --test tests/test_board_review.mjs tests/test_sizing.mjs` and `.venv/bin/python -m unittest discover -s tests -p site_smoke.py -k whiteboard -v`. The review is a discussion aid for analytics systems, not an infrastructure deployment or a load test.

## Advanced Interactive Architecture Designer · 2026-12-20

- [x] Simulate a visitor-drawn directed graph with animated transfers, component limits, queue status, failure and recovery. Preserve blank startup, design editing and JSON round trips.
- [x] Exercise overload, stopped output, replay of buffered work, source allocation, branches, cycle rejection and reduced motion. [Reproduction and scope](evidence/WHITEBOARD-FLOW.md).
- Runtime settings and incident history are session-only. No real infrastructure is provisioned or interrupted.

### Databricks design and simulation

- [x] Add managed Spark selection, Kafka to Delta sample, design review, failure and recovery controls, and an annotated notebook example.
- [x] Verify modeled queue growth and drain in unit tests and component failure, recovery and platform switching in Chromium.
- [ ] Separately validate checkpoint restart and Delta output on an authorized workspace before reporting real throughput or cost.

### Databricks Lakehouse Engineering Lab

- [x] Browser purchase simulation with incremental batches, additive channel, rejection, MERGE replay, snapshot inspection and presenter view. Mobile Chromium verified the timed DuckDB challenge and recovery from $8.00 to $10.50.
- [x] Workspace sources for Auto Loader, Scala Structured Streaming, Unity Catalog paths, Delta SQL and Lakeflow Jobs. Terraform validation and two mock plans passed locally.
- [x] Local Spark 4.0.3 and Delta 4.0.1 passed in 322.73 s. Six Bronze rows, one rejection, replayed batch 1, Silver version 1 read back, four rows after schema evolution and Gold points 16 and 9. The streaming query restarted in the same JVM. CI repeats this test before Pages.
- [ ] Verify deployment, notebook execution, permissions and costs on an approved Databricks workspace.

### Advanced Databricks Notebook and Spark Performance Engineering

- [x] Independent cell editor, browser DuckDB, timed sample SQL and local randomized SQL grading. The server keeps tests outside Pages. Presenter and mobile DAG checks passed in Chromium.
- [x] Animated five-strategy scheduling simulation and real task evidence kept separate. After JVM warm-up, three runs per plan over 200,000 synthetic rows yielded median query times of 407.86 ms (sort-merge) and 282.67 ms (broadcast). See lakehouse/performance/evidence.json for each run and its stage metrics.
- [x] Local Delta transaction inspection, MERGE, version read, OPTIMIZE (8 files to 2, 400 rows) and partition-filter checks.
- [x] Manual Scala join-plan notebook compiled against Spark 4.0.3 and Terraform mock checks passed. The Lakeflow task chain stays unchanged.
- [x] Verified Spark SQL, Scala and PySpark via loopback HTTP in separate Docker containers. Each summed 0 through 7 to 28. Five local checks passed in 156.58 seconds including timeout cleanup and cross-origin rejection.
- [ ] Hosted Databricks execution, distributed cluster performance and actual DBU spend remain unverified.

### Advanced Spark Execution, Debugging and Optimization Studio

- [x] Reopen saved cells and round-trip v4 code notebooks without execution. Browser smoke tests cover malformed imports, editor preservation and Spark challenge controls.
- [x] Record real Spark UI and event logs across six paired comparisons, including skew, AQE and partition pruning. Verify output parity and show task details on mobile.
- [x] Register the optional PySpark skew investigation via Terraform outside the three scheduled job tasks. Validate mock plans.
- [x] Captured five controlled incidents. Two distinct streaming JVMs preserved all four IDs. The standalone scheduler replaced executor 0 with 1 and produced identical scores on 80 rows. Shuffle loss, slow task and bounded allocation failure have separate assertions.
- [x] Add shared-session and private grading checks to the mandatory Spark job. See the matching Actions run for pass or failure on each revision.
- [ ] Hosted Databricks and production-scale capacity remain unverified.

### Scala, Terraform and CI/CD Engineering Studio

- [x] Validate case classes, parsing, duplicate handling, conflicting IDs and asynchronous release writing with ScalaTest and ScalaCheck (100 generated cases).
- [x] Run the generated 2-player, 25-point artifact through isolated Terraform create, no-op, drift detection, repair, failed precondition and destroy. Compare original state bytes so unordered diagnostic entries cannot cause spurious failures.
- [x] Rehearse promotion and byte-for-byte rollback in a temporary directory. Exercise simulated PR, approval, failed smoke check and recovery paths in mobile Chromium.
- [x] Add three learning levels, editable examples and timed debugging for each track. Local checks use isolated Spark, a fixed Terraform module or a release-policy evaluator.
- [ ] Live managed infrastructure, real production approval and production rollback remain unverified. These are outside the local rehearsal.

## Technical Interview Simulator & Live Coding Assessment Center — partial

- Implemented 52 level-specific questions, five shared coding exercises, timed rounds, embedded labs and board, rule-based probes, local voice practice, seven estimated dimensions and daily review.
- Verified locally in Chromium: navigation, early finish and timeout, history, public SQL, local grading adapters and synthetic audio. Isolated Python tests passed sequentially. Terraform and CI/CD assess configuration behavior only. No production incident was induced.
- Open checks: physical microphone compatibility and human calibration of English feedback. No semantic or spoken-answer grading. Verify CI and Pages for each published revision separately.

## Engineering roadmap

The following proposed extensions use a synthetic rewards service. Track each extension independently of the existing lab demonstrations. A stage passes when a reviewer can reproduce its acceptance check from a clean environment.

### Reference workload

Player 7 earns eight points twice, in events A and B. A retry delivers A again. Player 5 earns nine points in event C. The expected output contains three awards, two players and 25 points. Counting every delivery gives 33. Deduplicating by player and amount gives 17. This fixture exposes both errors.

Use an immutable event ID, UTC event time, ingestion time, schema version and source partition. Quarantine conflicting payloads that share an ID. Preserve the original input for deterministic replay.

| Stage | Extension | Depends on | Acceptance check |
|---|---|---|---|
| S1 | Reproducible workspace | Local runner | Restore a snapshot and compare sorted output hashes. Cancel a second run and verify project isolation and cleanup. |
| S2 | Python ingestion and incremental SQL | S1 | Inject HTTP 429, a repeated page and a crash before cursor update. Recover all expected events exactly once in the result. |
| S3 | Warehouse modeling and dbt | S2 | Compare full refresh and incremental backfill. Check dimension validity intervals, foreign keys and totals. |
| S4 | Orchestration and release | S3 | Block an incomplete window and a changed artifact digest. Restore the previous artifact and reconcile output. |
| S5 | Infrastructure and isolation | S4 | Test Terraform state separation, least privilege, worker restart and teardown in a disposable cluster. |
| S6 | Streaming recovery and performance | S4 | Interrupt Spark before committing a Kafka batch. Restore from checkpoint and reconcile every ID against the input ledger. |
| S7 | Semantic metrics | S3 | Reconcile cohort totals across SQL and an analytics export with late refunds and UTC boundaries. |
| S8 | ML data operations | S3, S4 | Reproduce retrieval metrics on versioned synthetic documents. Test access restrictions and dataset rollback. |

### Stage status

Claim a stage here before starting it. A stage passes after its reviewer reproduces the acceptance check.

| Stage | Status | Owner | Reviewer | Record |
|---|---|---|---|---|
| S1 | Passed on 2026-12-23 | Claude (AI agent) | Codex (AI agent) | [Evidence and handoff](evidence/WORKSPACE.md) |
| S2 | Passed on 2026-12-23 | Claude (AI agent) | Codex (AI agent) | [Evidence and handoff](evidence/INGESTION.md) |
| S3 | Passed on 2026-12-24 | Claude (AI agent) | Codex (AI agent) | [Evidence and handoff](evidence/WAREHOUSE.md) |
| S4 | Passed on 2026-12-25 | Claude (AI agent) | Codex (AI agent), closing review by other Claude agents | [Evidence and handoff](evidence/RELEASE.md) |
| S5 | Passed on 2027-01-01 | Claude (AI agent) | Other Claude agents (AI agents) | [Evidence and handoff](evidence/CLUSTER.md) |
| S6 | Unclaimed | | | |
| S7 | Passed on 2026-12-31 | Claude (AI agent) | Codex (AI agent), closing review by other Claude agents | [Evidence and handoff](evidence/METRICS.md) |
| S8 | Unclaimed | | | |

### Experiment design

1. Record the code revision, fixture seed, input digest, runtime versions, partitions and resource limits.
2. Run warm-up trials separately. Alternate the baseline and candidate in repeated A–B–B–A blocks with the same input and cache policy.
3. Check event counts, keys and totals before comparing performance. Retain failed runs and explain any exclusions.
4. Report unique accepted events per second, partition lag, stage latency percentiles (P50, P95 and P99), sample sizes, peak memory, shuffle bytes and spill. Specify the error-rate denominator.
5. Record the first failure, detection, restart and verified recovery times. Keep observed measurements, recorded demonstrations, simulations and cost estimates clearly labeled.

### Review and handoff

For each change, record the stage, revision, reproduction command, expected and actual results, remaining gaps and review outcome. Use synthetic fixtures and inspect the publication bundle before release.
