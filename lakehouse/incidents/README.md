# Spark incident lab

The incident runner uses the existing notebook image and synthetic input. It runs sequentially in one disposable container per scenario group. Each container is offline, binds Spark to loopback, uses a read-only root with temporary storage, and has limits of two CPUs, 1 GiB memory, and 192 processes. The runner has a time limit and removes each container on exit.

```sh
docker build -t studio-spark-notebook:4.0.3 lakehouse/runner
python3 lakehouse/incidents/capture.py --output /tmp/studio-incidents.json
```

| Scenario | Trigger and evidence |
| --- | --- |
| Slow partition | A single partition sleeps for 1.2 seconds during a Spark job. Its task reports the delay and all four row counts match the baseline. |
| Shuffle loss | Remove one output from the lab's private Spark scratch directory. The next action must record a `FetchFailed` event, rebuild the shuffle, and return the original result. |
| Heap allocation failure | Ask the driver JVM for one buffer larger than its maximum heap. Verify the exact Java error and a subsequent successful Spark query. This represents a bounded allocation failure inside a driver. |
| Checkpoint restart | Run two separate JVM drivers against a Structured Streaming file sink. Assert the same query ID, a new run ID and an output with all four event IDs exactly once. |
| Executor replacement | Request kill-and-replace from one local standalone Spark worker. Verify Spark listener events for the scheduler action and successful tasks on the replacement. |

Use `--scope local`, `--scope checkpoint`, or `--scope executor` to run a group individually. The published capture records the cases that actually passed. Durations are local observations for synthetic rows.

References [Spark event logging](https://spark.apache.org/docs/latest/monitoring.html) and [Spark standalone worker settings](https://spark.apache.org/docs/latest/spark-standalone.html).
