# Advanced Streaming Resilience & Failure Engineering Lab

[Replay the evidence](https://arslanmit.github.io/data-engineering-studio/resilience.html) · [Recorded JSON](resilience.json) · [Hosted workflow](../../.github/workflows/resilience.yml)

## What to demonstrate in an interview

Start with a prediction. If Kafka acknowledges four sends for three business IDs, how many physical records should the consumer expect? Inspect the producer sequence and retry counter before revealing the explanation. Next follow the Spark process through its first commit, forced stop and restart. Finish by comparing the two routing strategies in both orders.

```mermaid
flowchart LR
  T[Terraform workload] --> K[Three loopback KRaft brokers]
  K --> C[Kafka group 1 → 2 → 1]
  K --> D[Versioned events and DLQ]
  K --> B[Scala and Spark routing trials]
  K --> F[Kill partition leader and verify reads]
  I[Separate synthetic file stream] --> S[Spark driver]
  S --> P[Checkpoint and Parquet]
  P --> R[Fresh JVM after SIGKILL]
  I --> W[Event time aggregation]
```

## Evidence boundaries

- Terraform tracks the workload in local state. The [runner script](../../streaming/resilience.sh) manages three Kafka 4.0 containers on one ephemeral Ubuntu VM. All listeners bind to loopback. The brokers share a host, so this exercise cannot establish tolerance of host loss.
- [KafkaLab](../../streaming/bench/src/main/scala/KafkaLab.scala) checks stable membership and partition ownership around a controlled consumer join and leave. It sends six records per phase, commits and verifies offsets. Producer idempotence is tested through broker sequence state. A second application send is a new operation even if its business ID repeats. No network retry is forced.
- The JSON reader maps v1 to USD and accepts the v2 EUR field. It round-trips invalid input through a Kafka dead-letter topic and compares the complete serialized envelope, including original payload and source offsets. This is application-level compatibility testing without a schema registry.
- [CrashLab](../../streaming/bench/src/main/scala/CrashLab.scala) uses a separate synthetic file stream. A child JVM is killed after a durable Spark commit. Recovery time includes launching a new JVM, draining new input, reading the sink and shutting down. The query ID must survive and the run ID must change. This does not test a crash during an incomplete Kafka transaction.
- Ten-second Spark windows use a ten-second event-time delay. With a watermark at second 15, the event at second 5 belongs to a closed window. The event at second 21 can still update the open window containing second 25. Advancing event time to second 50 finalizes the count.
- Failover uses a dedicated single-partition topic with replication factor three and minimum in-sync replicas two. A synchronous write precedes the leader kill. The test waits for a different leader, writes again, and reads both payloads in order. This topic is separate from the routing trials.
- [StreamingBench](../../streaming/bench/src/main/scala/StreamingBench.scala) runs two unreported warm-ups and four measured trials in ABBA order on one Spark local[2] session. A routes all 600 IDs to partition zero, B routes 200 to each partition. The first 120 events are checkpointed, then 480 events accumulate. Throughput covers the restart drain only. Each trial has 600 event samples but just five addBatch samples. P95 and P99 of five observations both select the maximum. Two repetitions per strategy reduce order bias without establishing statistical significance. See the [original measurement definitions](STREAMING-LAB.md).

## Reproduction and promotion

Run **Advanced resilience benchmark** from GitHub Actions. Check final status and teardown. The workflow prints JSON fields prefixed with `RESILIENCE_` after validating the results. Import all fields together with `python -m scripts.import_resilience RUN_ID` from the repository root. The importer checks workflow name, conclusion and teardown before writing the file. Run `python -m unittest discover -s tests -p test_resilience_capture.py` and the Studio and Pages browser checks. The Pages build independently applies the same evidence validator. Opening the published page never starts compute or triggers a fault.

## Measured on 2026-12-19 UTC

[Run 50530263048](https://github.com/arslanmit/data-engineering-studio/actions/runs/50530263048) passed including cleanup. [The first attempt](https://github.com/arslanmit/data-engineering-studio/actions/runs/50519990826) stopped at DLQ verification. The revised check compares the full serialized message so Jackson integer width cannot change equality after decoding.

| Check | Observation |
| --- | --- |
| Group | 1 → 2 → 1 members, partitions 3 → 1+2 → 3. 18 IDs, zero missing, duplicates or residual lag |
| Producer | Last sequence 3, four physical records, three distinct application IDs. Zero client retries observed |
| Compatibility | USD default and EUR accepted. Unsupported version and invalid amount read back from the DLQ |
| Driver | Exit 137 after six committed rows. 12 IDs after restart, zero missing or duplicate IDs, 5380.818 ms recovery |
| Watermark | One late event accepted and one dropped by Spark. Two records in the finalized 20–30 second window |
| Broker | Leader 2 → 3. Both messages verified across the outage |

| Trial | Route | Restart events/s | End-to-end P50 / P95 / P99 (ms) |
| --- | --- | ---: | --- |
| 1 | Skewed | 441.58 | 864.08 / 1108.83 / 1108.87 |
| 2 | Balanced | 267.42 | 1435.56 / 1817.34 / 1817.37 |
| 3 | Balanced | 279.14 | 1409.15 / 1742.89 / 1742.92 |
| 4 | Skewed | 435.61 | 877.23 / 1129.88 / 1129.92 |

All four trials reconciled 600 unique IDs each. Spark backlog fell from 480 to zero and audit group lag from 600 to zero in each trial. Balanced routing had lower restart throughput and higher P95 in both orderings. The earlier one-broker comparison showed lower P95 for balanced routing. Cluster topology, warm-up and host variability changed between experiments. No single cause can be inferred. Review each stage in the lab before recommending a routing policy.
