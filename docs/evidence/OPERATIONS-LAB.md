# Observability & Data Engineering Operations Lab

## Three-minute walkthrough

1. Open [Operations Lab](https://arslanmit.github.io/data-engineering-studio/operations.html). Read the UTC capture time and event count. Explain where this sample was measured. To collect another sample, start local Studio and open `/operations`.
2. Choose the stalled source. At window 6 the newest committed event is six seconds old even though no events are queued. Check inbound delivery before adding consumers.
3. Switch to the slow consumer. At window 4, six events arrive per second and only two can be processed. Lag reaches 12 events. After capacity increases, lag returns to zero at window 6 while P95 is still 1,060 ms. The consumer just committed older events. Advance one window and check the alert again.
4. Compare the service targets. The two incidents have identical SLO attainment and different impact on the example freshness agreement. Explain why a single metric cannot identify the bottleneck.

## Reading the measurements

Each measurement uses a temporary SQLite database, synthetic events and a checkpointed consumer. Pages captures the build machine. Local Studio runs on the Studio host. Neither samples a live Kafka broker. Disk speed, transaction overhead and workload scheduling affect the result.

- **Lag** counts produced events minus processed events. Peak lag is sampled after the producer burst. Final lag is sampled after the drain.
- **Throughput** divides committed event count by elapsed consumer drain time. The producer burst is outside the denominator.
- **Freshness** is the age of the newest committed event at capture, in seconds.
- **Latency** uses a monotonic clock per event. Queue time includes the producer transaction and wait until consumption begins. Processing time includes checkpoint commit. End-to-end percentiles are computed from individual total durations. Adding stage percentiles would give an unreliable estimate.
- **Percentiles** use nearest rank. With 48 observations P99 is the maximum. An empty simulated window has no latency samples.

## Modeled incidents

Each incident has eight one-second windows. Alert thresholds are strict upper limits of two seconds freshness, five queued events and 500 ms P95. An internal SLO asks for 95% of windows without alerts. The example SLA asks for 99% of windows at or below four seconds freshness. These targets are teaching examples. Alert messages stay inside the lab.

| Simulation | Peak lag | Maximum age | SLO windows | SLA windows |
| --- | ---: | ---: | ---: | ---: |
| Slow consumer | 12 | 3 s | 4/8 | 8/8 |
| Stalled source | 0 | 6 s | 4/8 | 6/8 |

Each timeline is computed from configured arrivals and capacity. The diagnosis explains the injected cause. No production root cause is inferred. The final healthy window does not erase earlier breaches.

## Reproduce

```sh
python -m pipeline.operations
python -m unittest discover -s tests -p 'test_operations*.py' -v
python -m unittest discover -s tests -p browser_smoke.py -k operations -v
python -m unittest discover -s tests -p site_smoke.py -k operations -v
```

## Local evidence · 2026-12-19 11:48:07 UTC

[Raw measurement](operations-sample.json) from one isolated run. All 48 consumer attempts committed, giving 48 latency samples and a 0% error rate. Failed consumer attempts count toward the error rate and are excluded from latency samples. Lag fell from 48 to zero. The drain took 0.015233083 seconds, equivalent to 3,151.04 events/s over that short interval. Freshness was 16.618 ms.

| Stage | P50 ms | P95 ms | P99 ms |
| --- | ---: | ---: | ---: |
| Producer and queue | 15.551 | 16.102 | 16.805 |
| Consumer processing | 0.300 | 0.401 | 0.584 |
| End to end | 15.887 | 16.402 | 17.143 |

The [published capture](https://arslanmit.github.io/data-engineering-studio/operations.json) comes from a separate CI execution. The build checks sample counts, errors, final lag and measurement labels. Timing values may vary by host and are not release thresholds.

Local Python discovery passed 95 tests and skipped three opt-in Docker tests. All 17 Studio and four Pages Chromium tests passed. Operations coverage includes an injected consumer failure, temporary storage cleanup, rejected cross-origin and custom workloads, blocked mislabeled captures, incident selection, recovery and mobile layouts at 320, 390, 768 and 1366 pixels.
