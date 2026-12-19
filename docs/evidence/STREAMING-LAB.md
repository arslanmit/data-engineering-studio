# Distributed Streaming & Performance Engineering Lab

## Walkthrough

Open the [recorded comparison](https://arslanmit.github.io/data-engineering-studio/streaming.html). Predict which partition will constrain the first run. Toggle routing, inspect the recorded batches and compare producer acknowledgement time with Kafka wait and Spark write time. Ask whether a change in throughput proves that routing alone caused the difference.

```mermaid
flowchart LR
    T[Terraform workload] --> P[Scala producer]
    P --> K[Kafka · 3 partitions]
    K --> G[Independent audit consumer group]
    K --> S[Spark Structured Streaming]
    S --> C[Checkpoint]
    C --> S
    S --> F[Parquet sink]
    F --> R[ID reconciliation]
    G --> R
    R --> V[Evidence checks]
```

## Scope and methodology

- A dedicated GitHub-hosted Ubuntu VM runs one loopback Kafka broker, replication factor one, and Spark 4.0.1 in local two-thread mode. The Scala 2.13 benchmark is separate from the existing Scala Academy build. No live service, warehouse credentials or public write endpoint is required.
- Terraform's built-in resource tracks the workload in temporary local state. The shell starts Kafka and removes the container on exit. The Scala program uses fresh topic names and a temporary sink and checkpoint directory. The workflow destroys Terraform state resources and checks the state list.
- Both routes publish IDs 0–599. Baseline concentrates traffic on partition 0. The alternative routes IDs modulo three. Real synthetic events are used. The public and local pages read the same recorded JSON without launching infrastructure.
- Spark drains 120 records with AvailableNow and stops cleanly. The producer adds 480 more. A new run resumes with the same persistent query ID and a different run ID. The sink must contain each expected ID exactly once. The test covers planned restart, with no broker failover or mid-commit crash.
- The fixed 120-offset trigger cap tests bounded admission under backlog. It does not exercise adaptive throttling. An independent Kafka consumer group subscribes to the three partitions, validates the IDs and commits its own offsets. Its lag is separate from Spark checkpoint progress.
- Throughput counts the 480 records drained after restart divided by restart wall time including query startup and shutdown. Delivery error rate counts missing and duplicate IDs divided by 600. Transport or execution errors abort the benchmark. Results do not measure the broker's internal retries.
- Nearest-rank P50/P95/P99 use 600 event samples for producer send to acknowledgement, acknowledgement to batch start and send to trigger completion. The latter two use Spark progress timestamps. Processing uses the addBatch duration per nonempty trigger. Five batches give a very coarse tail estimate. P95 and P99 both select the largest batch duration.
- The skewed run precedes the balanced run in one Spark session. JVM warm-up, caching and host scheduling can affect either result. This is a bounded comparison. Repeated order-randomized tests and sustained multi-node workloads remain open.

## Reproduction

Use **Actions → Isolated streaming benchmark → Run workflow** on GitHub. The hosted-runner guard protects developer machines. A successful job prints a single `STREAM_CAPTURE=` line after the evidence checks. Check the teardown and the final job status before promoting a capture. Save only the JSON after the prefix in `docs/evidence/streaming.json`. The standard Pages build validates this file again. A failed benchmark must not replace a previously verified capture.

```sh
python3 streaming/verify.py docs/evidence/streaming.json
python3 -m unittest discover -s tests -p test_streaming_capture.py -v
```

[Scala implementation](../../streaming/bench/src/main/scala/StreamingBench.scala) · [Terraform contract](../../streaming/infra/main.tf) · [Runner](../../streaming/run.sh) · [Workflow](../../.github/workflows/streaming.yml)

## Verified capture · 2026-12-19 17:40:25 UTC

[Hosted benchmark 50518525504](https://github.com/arslanmit/data-engineering-studio/actions/runs/50518525504) at commit `d0a937dde351539e77675d24b717dc51d59e5fea` completed successfully. The log confirms one Terraform resource destroyed and isolated workload removal. [Captured JSON](streaming.json)

| Observation | Baseline | Balanced |
| --- | ---: | ---: |
| Partition counts | 600 / 0 / 0 | 200 / 200 / 200 |
| Restart time (s) | 1.420 | 1.914 |
| Restart events/s | 337.92 | 250.76 |
| Spark restart backlog | 480 → 0 | 480 → 0 |
| Audit group lag | 600 → 0 | 600 → 0 |
| Missing / duplicate IDs | 0 / 0 | 0 / 0 |

| Stage in ms | Baseline P50 / P95 / P99 | Balanced P50 / P95 / P99 |
| --- | --- | --- |
| Producer ACK | 16.36 / 121.43 / 122.20 | 10.19 / 241.29 / 241.56 |
| ACK to batch | 1090.78 / 1702.28 / 1702.36 | 1339.63 / 1726.68 / 1726.69 |
| Spark addBatch | 123 / 1866 / 1866 | 148 / 1214 / 1214 |
| End to end | 1273.51 / 4075.71 / 4076.55 | 1591.53 / 1934.23 / 1934.40 |

In this run balanced routing reduced end-to-end P95 by 52.5%, while restart throughput fell 25.8% and median latency rose. The restart throughput denominator excludes the initial 120 events. End-to-end percentiles include them. Investigate the first trigger and repeat in reverse order before choosing a route.
