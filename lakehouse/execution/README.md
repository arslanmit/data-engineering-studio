# Spark execution experiments

This lab measures an isolated Spark application with two local worker threads. It uses synthetic events and temporary Parquet, warehouse, shuffle and Spark event-log files. The diagrams in the public lab read the measurement record. A diagram animation changes the display only.

## Run the experiment

Use Java 17 and Python 3.12. Install the repository's pinned Spark dependencies in a separate environment.

```bash
python3.12 -m venv /tmp/studio-execution-venv
/tmp/studio-execution-venv/bin/python -m pip install -r lakehouse/local/requirements.txt
/tmp/studio-execution-venv/bin/python lakehouse/execution/benchmark.py \
  --output /tmp/studio-execution.json --ui-seconds 30
```

Open the loopback URL the command prints to see Spark's Jobs, Stages and Executors tabs. The optional hold time keeps the UI open after measurement. It accepts 0 to 120 seconds. With the default of zero seconds, the runner still captures summary rows from the loopback REST API and closes Spark before writing the evidence file.

| Experiment | Comparison and assertion |
|---|---|
| Joins | Sort-merge and broadcast hash join produce identical segment counts and points totals. Both physical operators are asserted. |
| Salting | A deterministic salt spreads the hot key over eight values. Only the hot dimension key is replicated. Each original event still matches one dimension row. |
| AQE | The same sort-merge join runs with adaptive execution off and on. The adaptive plan must report the skew split. The synthetic workload uses small partition-size thresholds to show an adaptive split on two local threads. |
| Cache | Recompute a synthetic hash projection or aggregate a materialized in-memory table. Cache construction time is recorded separately. Compare it with savings across repeated actions to find the break-even point. |
| Repartition and coalesce | Reduce eight inputs to four output partitions. Compare identical global row counts, ID sums and points sums while retaining observed partition row counts. |
| Partition pruning | Aggregate all four Parquet partitions and select one result in the driver, or filter the day before aggregation. The two approaches agree on the selected day's output. The scan operator reports four files and one file respectively. |

Each pair has one warm-up per plan and three measured samples per plan. Pair order alternates baseline-first, optimized-first, baseline-first. Action time uses a driver wall-clock timer around collection. Stage IDs, dependencies, executor IDs, task durations, shuffle, spill, task execution memory and GC come from successful Spark task events. Task percentiles use nearest rank. Spark's task GC metric covers GC seen during the task, which can overlap between local threads. Peak task execution memory covers Spark's tracked operator memory. The Spark UI executor memory field reports storage memory, with distinct semantics.

[evidence.json](evidence.json) is a recorded run. Timings can vary between invocations and environments. Use the configured strategy, output parity and physical plan assertions for correctness. The local application measures one executor in the driver process, with no inter-node network costs or Databricks DBUs.
