# Local Spark performance and Delta maintenance

These exercises use synthetic rows in a disposable Spark application with two worker threads. The Spark task events describe work on this machine. They cannot predict costs, network transfers, spill or speedup on a production cluster.

## Reproduce

Use Java 17 and Python 3.12. The environment and the first invocation download pinned open-source dependencies.

```bash
python3.12 -m venv /tmp/studio-performance-venv
/tmp/studio-performance-venv/bin/python -m pip install -r lakehouse/local/requirements.txt
/tmp/studio-performance-venv/bin/python lakehouse/performance/benchmark.py --output /tmp/studio-performance.json
```

Use `--joins-only` to skip Delta maintenance on a quick join run. `--rows` adjusts the synthetic workload. The published run uses the default row count.

## Compare the two join plans

Both plans aggregate the same skewed fact table against the same 1,000-key dimension. The pipeline verifies every output group and row count. A merge hint forces a sort-merge join in the baseline. The other plan broadcasts the small dimension. Adaptive Query Execution and automatic broadcast are disabled in both plans to isolate the choice of join. The first execution of each variant warms the JVM. Three measured pairs follow in baseline-first, broadcast-first, baseline-first order.

| Metric | Observation |
|---|---|
| Action time | Wall time around Spark's collect action. Includes execution and collecting the small result. |
| Task duration | Task finish minus launch time for successful attempts. P50, P95 and P99 use the nearest-rank percentile. |
| Shuffle reads and writes | Spark task event totals. Reads sum local and remote bytes. Broadcast transfer does not appear as shuffle. |
| Peak task memory | Maximum peak execution memory reported for one task. It covers tracked execution data structures such as joins and shuffles. |
| Spill | Memory and disk spill bytes, summed across tasks. Zero is a valid observation for this workload. |
| Stage graph | Stage IDs and dependencies from Spark's event log. Stage counters and percentiles use task metrics for that stage. |

Inspect the physical plans alongside the measurements. Broadcasting also allocates memory for the build-side relation. A join hint cannot establish that a relation fits comfortably into each executor's memory. For the metric definitions, see [Spark Web UI](https://spark.apache.org/docs/4.0.0/web-ui.html).

## Inspect a Delta transaction sequence

1. Write two partitions from four tasks to produce small files in a temporary Delta table.
2. Run the Delta OPTIMIZE API and verify that the same 400 rows and points remain after compaction.
3. Select a single partition and use row metadata to count observed files. Check the physical scan's partition filter.
4. Update one value with MERGE and read the original value using version 0.
5. Parse the transaction log into action counts per version. OPTIMIZE adds compacted files and marks replaced files for removal. Historical versions still have their own file sets.

The script reports observed file paths only as counts. It discards the Spark app's temporary write, event log and workspace directories on exit. See [Delta optimizations](https://docs.delta.io/optimizations-oss/) and [Delta table history](https://docs.delta.io/delta-utility/) for engine semantics.
