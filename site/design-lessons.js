const repo = 'https://github.com/arslanmit/data-engineering-studio/blob/main/';

export const lessons = [
  {
    title: 'Gaming data model',
    summary: 'Model player activity and revenue at separate grains.',
    body: 'Use one row per player per UTC day for activity and one row per transaction for purchases. Join each fact to player and date dimensions. Calculate DAU from the activity fact and aggregate revenue by currency before joining daily totals. A direct fact-to-fact join can multiply purchase amounts.',
    language: 'sql',
    code: `WITH fact_player_day(day_utc, player_id) AS (
  VALUES (DATE '2026-01-01', 'p1'), (DATE '2026-01-01', 'p2')
), fact_purchase(day_utc, purchase_id, cents, currency) AS (
  VALUES (DATE '2026-01-01', 'order-1', 299, 'USD'),
         (DATE '2026-01-01', 'order-2', 499, 'USD')
), activity AS (
  SELECT day_utc, COUNT(*) AS dau FROM fact_player_day GROUP BY day_utc
), revenue AS (
  SELECT day_utc, SUM(cents) AS usd_cents
  FROM fact_purchase WHERE currency = 'USD' GROUP BY day_utc
)
SELECT day_utc, dau, COALESCE(usd_cents, 0) AS usd_cents
FROM activity LEFT JOIN revenue USING (day_utc);`,
    links: [{ label: 'DuckDB purchase reconciliation', href: repo + 'pipeline/purchases.py' }],
  },
  {
    title: 'Data contracts and compatibility',
    summary: 'Define what an event means before committing its schema.',
    body: 'Carry a stable event ID and a UTC event timestamp. Keep ingestion time separately. Version the payload and preserve producer identity for incident response. A v2 reader can normalize a v1 purchase to USD when the historical contract guarantees USD. Send unsupported versions and invalid amounts to a dead-letter queue with source offsets and the validation reason. Test both versions before releasing either producer or consumer.',
    language: 'json',
    code: `{"version": 1, "event_id": "order-1", "amount_cents": 299}
{"version": 2, "event_id": "order-2", "amount_cents": 499, "currency": "EUR"}`,
    links: [
      { label: 'Scala contract and tests', href: repo + 'scala/README.md' },
      { label: 'Kafka schema and dead-letter lab', href: './resilience.html' },
    ],
  },
  {
    title: 'Batch and streaming',
    summary: 'Choose processing cadence from the product deadline.',
    body: 'A fraud hold may need an event in seconds. A daily cohort report can use closed partitions. Streaming needs progress checkpoints, replay and late-data handling. Schedule closed-hour reconciliation in Airflow before serving aggregate KPIs. Decide which numbers are provisional and who owns the correction when late events move a metric.',
    language: 'sh',
    code: `# From the repository root with the documented local dependencies
python -m unittest discover -s tests -p test_bronze_report.py
bash orchestration/smoke.sh`,
    links: [
      { label: 'Airflow isolated runs', href: repo + 'orchestration/README.md' },
      { label: 'DuckDB Bronze quality gate', href: repo + 'pipeline/bronze_report.py' },
      { label: 'Spark throughput and lag measurements', href: './streaming.html' },
    ],
  },
  {
    title: 'Lambda and Kappa',
    summary: 'Make replay, correction and serving trade-offs explicit.',
    body: 'Lambda combines a fast streaming path with batch recomputation from immutable history. It can reconcile long backfills but needs agreement across both computation paths. Kappa replays retained events through the streaming job to rebuild views. Before choosing Kappa, test how long historical replays take and whether log or archived event retention covers the correction window.',
    language: 'sh',
    code: `# Exercise the isolated repair path used for closed-hour reconciliation
python -m unittest discover -s tests -p test_reliability.py -v
# Exercise application-level replay and checkpoint behavior
python -m unittest discover -s tests -p test_recovery.py -v`,
    links: [
      { label: 'Backfill and replay', href: './reliability.html' },
      { label: 'Spark checkpoint and Kafka lag', href: repo + 'streaming/bench/src/main/scala/StreamingBench.scala' },
    ],
  },
  {
    title: 'Exactly-once effects',
    summary: 'Specify which duplicate effects the design prevents.',
    body: 'Producer idempotence covers protocol retries within its scope. Retrying the same business event as a new send can create another Kafka record. Use a stable business key, reconcile conflicting payloads, and make the sink replay-safe. A checkpoint records progress. A separate sink check proves whether the expected IDs appeared exactly once after restart.',
    language: 'sql',
    code: `-- DuckDB example: one authoritative record per business event.
-- Use only after the conflict gate confirms retries have the same payload.
WITH staged(event_id, delivery_seq, cents) AS (
  VALUES ('order-1', 1, 299), ('order-1', 2, 299), ('order-2', 3, 499)
)
SELECT event_id, cents FROM staged
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY event_id ORDER BY delivery_seq DESC
) = 1 ORDER BY event_id;`,
    links: [
      { label: 'Real Kafka and Spark recovery evidence', href: './resilience.html' },
      { label: 'Duplicate and payload conflict checks', href: repo + 'pipeline/purchases.py' },
      { label: 'Spark Kafka integration reference', href: 'https://spark.apache.org/docs/4.0.1/streaming/structured-streaming-kafka-integration.html' },
    ],
  },
  {
    title: 'Cloud and warehouse design',
    summary: 'Choose where to ingest, retain and serve events.',
    body: 'An AWS design can pair managed Kafka with S3. A GCP design can pair Pub/Sub with Cloud Storage when consumer semantics can change. Retain raw events before warehouse transformations. Snowflake can serve curated dimensions and facts, while DuckDB can independently reconcile a sampled Parquet extract. Review regional availability, egress and provider-specific recovery before committing to a topology.',
    language: 'sql',
    code: `-- Snowflake example. Use an isolated warehouse and approved role.
-- The staging gate has already reconciled payload conflicts by event_id.
MERGE INTO fact_purchase AS target
USING (
  SELECT event_id, amount_cents, currency
  FROM purchase_stage
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY event_id ORDER BY ingest_sequence DESC
  ) = 1
) AS source
ON target.event_id = source.event_id
WHEN NOT MATCHED THEN
  INSERT (event_id, amount_cents, currency)
  VALUES (source.event_id, source.amount_cents, source.currency);`,
    links: [
      { label: 'Snowflake MERGE reference', href: 'https://docs.snowflake.com/en/sql-reference/sql/merge' },
      { label: 'DuckDB archive verifier', href: repo + 'pipeline/bronze_report.py' },
    ],
  },
  {
    title: 'Terraform modules and environments',
    summary: 'Version the same module contract across isolated environments.',
    body: 'Define validated inputs and explicit outputs. Pin module revisions for deployed environments, restrict state access, and inspect the planned changes before apply. The public Terraform lab uses a local traffic module and exercises a disposable lifecycle. Use separate state and access boundaries for stages in a cloud design.',
    language: 'hcl',
    code: `# From infra/main.tf. Run bash infra/check.sh to exercise the module.
module "traffic" {
  source  = "./modules/traffic"
  traffic = var.traffic
}

output "traffic" {
  description = "Applied configuration for the local Python traffic simulation."
  value       = module.traffic.configuration
}`,
    links: [
      { label: 'Terraform root module call', href: repo + 'infra/main.tf' },
      { label: 'Terraform module contract', href: repo + 'infra/modules/traffic/main.tf' },
      { label: 'HashiCorp module block reference', href: 'https://developer.hashicorp.com/terraform/language/block/module' },
    ],
  },
  {
    title: 'CI/CD and recovery decisions',
    summary: 'Tie release criteria to correctness, freshness and recovery.',
    body: 'Run contract, infrastructure and scheduler checks before publish. Require a known schema compatibility window and a response plan for failed validation. Use a previous verified artifact for code rollback when compatible. Plan data corrections independently. Validate RTO and RPO by measuring time to restore a usable service and identifying the newest recoverable event after a drill.',
    language: 'sh',
    code: `# From an authenticated checkout, inspect the latest Portfolio CI result
gh run list --workflow ci.yml --limit 1 \
  --json conclusion,headSha,status,url
# Inspect the release artifact and all required jobs through its run link`,
    links: [
      { label: 'Portfolio CI workflow', href: repo + '.github/workflows/ci.yml' },
      { label: 'Operations and service objectives', href: './operations.html' },
      { label: 'Observed recovery evidence', href: repo + 'docs/evidence/RESILIENCE-LAB.md' },
    ],
  },
  {
    title: 'Kafka partitions and Spark sizing',
    summary: 'Tie partition progress and executor headroom to measured bottlenecks.',
    body: 'Set an initial event-per-trigger cap and monitor each partition backlog. Capacity depends on payload size, transformations, shuffle and sink writes. Inspect state size, spill and peak memory before tuning executor counts. This Scala excerpt uses the lab’s local Kafka source and takes its cap from the workload contract.',
    language: 'scala',
    code: `val stream = spark.readStream.format("kafka")
  .option("kafka.bootstrap.servers", Broker)
  .option("subscribe", topic)
  .option("startingOffsets", "earliest")
  .option("maxOffsetsPerTrigger", cap.toString)
  .load()
  .selectExpr("CAST(value AS STRING) AS id", "partition", "offset")`,
    links: [
      { label: 'Scala Spark benchmark source', href: repo + 'streaming/bench/src/main/scala/StreamingBench.scala' },
      { label: 'Compare measured partition strategies', href: './streaming.html' },
    ],
  },
  {
    title: 'Sizing and cost assumptions',
    summary: 'Price the selected topology using independently stated units.',
    body: 'Start with average and peak events per second. Size partitions against measured service rates at your payload size and check skew. Estimate storage from daily bytes, retention, compression and copies. Account separately for broker and executor uptime, warehouse usage, storage and network transfer. Update illustrative unit rates for your region before presenting a budget.',
    language: 'python',
    code: `from math import ceil

daily_events = 10_000_000 * 60
peak_events_per_second = daily_events / 86_400 * 8
# Example rate after utilization headroom. Replace with target measurements.
effective_rate_per_partition = 1_500
print(ceil(peak_events_per_second / effective_rate_per_partition))`,
    links: [
      { label: 'Measured streaming results and sample limits', href: repo + 'docs/evidence/STREAMING-LAB.md' },
    ],
  },
];

export const challenges = [
  {
    question: 'The game has 10 million DAU. During a live event, one region sends half the events and the busiest Kafka partition falls behind. What should you check first?',
    options: ['Increase the retention period.', 'Compare per-partition arrivals, drain rates and key skew.', 'Increase warehouse compute.'],
    answer: 1,
    explanation: 'The bottleneck is partition-specific. Confirm the skew and test the ordering requirements before changing partition keys or adding capacity.',
  },
  {
    question: 'An app retries a confirmed purchase with the same order ID after a timeout. The Kafka producer has idempotence enabled. What protects reported revenue?',
    options: ['Wait for the next Spark checkpoint.', 'Increase the number of partitions.', 'Reconcile and write each stable purchase ID once in the sink.'],
    answer: 2,
    explanation: 'The retailer observes one purchase. An application resend can be a separate Kafka operation, so preserve the business key, detect conflicts and make the sink replay-safe.',
  },
  {
    question: 'Store sales are due at 09:00 UTC. The most recent Bronze hour has no manifest. What should the reporting job do?',
    options: ['Flag the report as incomplete and reconcile the source interval before release.', 'Publish the missing hour as zero.', 'Replace the hour with yesterday’s value.'],
    answer: 0,
    explanation: 'An absent manifest leaves the hour unverified. The team should distinguish missing input from genuinely zero sales and announce incomplete coverage.',
  },
  {
    question: 'A fraud hold needs a decision in seconds and a corrected finance report needs full history. What architecture is defensible?',
    options: ['Refresh both outputs monthly.', 'Use a low-latency path for holds and a reconciled historical path for finance.', 'Use a separate copy of the event with a new business ID.'],
    answer: 1,
    explanation: 'The workloads have different freshness and correctness needs. Use stable identifiers and common business rules to reconcile outcomes across both paths.',
  },
  {
    question: 'The recovery objectives are RTO 30 minutes and RPO 5 minutes. A drill restores a usable report after 20 minutes from data that was 12 minutes behind at the failure. Which objective was met?',
    options: ['RTO and RPO.', 'RPO only.', 'RTO only.'],
    answer: 2,
    explanation: 'The service returned in 20 minutes, meeting the 30-minute RTO. The recoverable data lag was 12 minutes, above the 5-minute RPO.',
  },
  {
    question: 'A new purchase schema adds a currency field. Old records were USD by contract. How should the migration treat them?',
    options: ['Keep v1 readable, apply the USD default and test v1 and v2 with their expected outcomes.', 'Infer currency from the current player region.', 'Drop all old purchases when the first v2 record arrives.'],
    answer: 0,
    explanation: 'A version-aware reader can apply the contract’s known historical default. Keep schema compatibility checks in CI and record unexpected events in a dead-letter queue.',
  },
  {
    question: 'After a release, streaming lag stays at zero but the most recent event is four hours old. What is the next diagnostic step?',
    options: ['Scale Spark immediately.', 'Check source health and compare event-time freshness with arrival time.', 'Set the latency dashboard to green.'],
    answer: 1,
    explanation: 'The queue can be empty when upstream stops delivering. Compare source availability and the timestamps of the newest published records.',
  },
  {
    question: 'Two isolated trials show lower throughput with balanced routing. How would you defend a partition decision for launch?',
    options: ['Choose balanced immediately because the broker counts look even.', 'Roll out the fastest trial result to production.', 'Collect representative tests under sustained load and compare lag, tail latency and ordering requirements.'],
    answer: 2,
    explanation: 'The existing runs measured a bounded load. The launch decision needs evidence at representative event volumes, key distributions and recovery targets.',
  },
];
