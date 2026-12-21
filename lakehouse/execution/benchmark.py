"""Capture Spark execution and task evidence for isolated performance exercises."""

import argparse
import re
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from urllib.parse import quote, urlsplit
from urllib.request import ProxyHandler, build_opener

from pyspark.sql import SparkSession, functions as F


PARTITIONS = 8
DIMENSION = 1000


def isolated_spark(root, logs):
    for variable in ("SPARK_REMOTE", "SPARK_CONNECT_MODE_ENABLED", "SPARK_HOME",
                     "PYSPARK_GATEWAY_PORT", "PYSPARK_GATEWAY_SECRET", "PYSPARK_SUBMIT_ARGS",
                     "SPARK_CONF_DIR", "SPARK_LOCAL_DIRS", "HADOOP_CONF_DIR",
                     "SPARK_PUBLIC_DNS", "SPARK_LOCAL_HOSTNAME"):
        os.environ.pop(variable, None)
    os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
    builder = SparkSession.builder
    for key, value in {
        "spark.master": "local[2]",
        "spark.app.name": "Studio Spark Execution Lab",
        "spark.driver.host": "127.0.0.1",
        "spark.driver.bindAddress": "127.0.0.1",
        "spark.ui.enabled": "true",
        "spark.ui.port": "0",
        "spark.ui.showConsoleProgress": "false",
        "spark.hadoop.fs.defaultFS": "file:///",
        "spark.local.dir": str(root / "scratch"),
        "spark.sql.warehouse.dir": str(root / "warehouse"),
        "spark.sql.shuffle.partitions": str(PARTITIONS),
        "spark.sql.autoBroadcastJoinThreshold": "-1",
        "spark.sql.adaptive.autoBroadcastJoinThreshold": "-1",
        "spark.sql.adaptive.enabled": "false",
        "spark.sql.adaptive.coalescePartitions.enabled": "false",
        "spark.sql.adaptive.skewJoin.enabled": "true",
        "spark.sql.adaptive.skewJoin.skewedPartitionFactor": "2",
        "spark.sql.adaptive.skewJoin.skewedPartitionThresholdInBytes": "4096",
        "spark.sql.adaptive.advisoryPartitionSizeInBytes": "65536",
        "spark.sql.adaptive.forceOptimizeSkewedJoin": "true",
        "spark.eventLog.enabled": "true",
        "spark.eventLog.compress": "false",
        "spark.eventLog.rolling.enabled": "false",
        "spark.eventLog.dir": logs.as_uri(),
    }.items():
        builder = builder.config(key, value)
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def task_row(event):
    info = event["Task Info"]
    metrics = event["Task Metrics"]
    read = metrics["Shuffle Read Metrics"]
    return {
        "id": info["Task ID"],
        "partition": info.get("Partition ID", info["Index"]),
        "executor": info["Executor ID"],
        "duration_ms": info["Finish Time"] - info["Launch Time"],
        "gc_ms": metrics["JVM GC Time"],
        "peak_task_memory_bytes": metrics["Peak Execution Memory"],
        "shuffle_read_bytes": read["Local Bytes Read"] + read["Remote Bytes Read"],
        "shuffle_write_bytes": metrics["Shuffle Write Metrics"]["Shuffle Bytes Written"],
        "memory_spill_bytes": metrics["Memory Bytes Spilled"],
        "disk_spill_bytes": metrics["Disk Bytes Spilled"],
    }


def summarize(tasks):
    durations = sorted(task["duration_ms"] for task in tasks)
    return {
        "task_count": len(tasks),
        **{f"task_p{p}_ms": durations[math.ceil(len(durations) * p / 100) - 1] for p in (50, 95, 99)},
        "peak_task_memory_bytes": max(task["peak_task_memory_bytes"] for task in tasks),
        **{key: sum(task[key] for task in tasks) for key in (
            "gc_ms", "shuffle_read_bytes", "shuffle_write_bytes", "memory_spill_bytes", "disk_spill_bytes")},
    }


def telemetry(experiments, logs):
    stages_for_group = defaultdict(set)
    jobs_for_group = defaultdict(set)
    parents = {}
    tasks = defaultdict(list)
    for path in sorted(logs.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                event = json.loads(line)
                name = event["Event"]
                if name == "SparkListenerJobStart":
                    group = (event.get("Properties") or {}).get("spark.jobGroup.id")
                    if group:
                        stages_for_group[group].update(event["Stage IDs"])
                        jobs_for_group[group].add(event["Job ID"])
                elif name == "SparkListenerStageCompleted":
                    info = event["Stage Info"]
                    parents[info["Stage ID"]] = info["Parent IDs"]
                elif name == "SparkListenerTaskEnd" and event["Task End Reason"]["Reason"] == "Success":
                    tasks[event["Stage ID"]].append(task_row(event))
    for experiment in experiments:
        for variant in ("baseline", "optimized"):
            for sample in experiment[variant]["samples"]:
                group = sample.pop("group")
                stages = sorted(stage for stage in stages_for_group[group] if tasks[stage])
                sample["job_ids"] = sorted(jobs_for_group[group])
                sample["stages"] = [
                    {"id": stage, "parent_ids": parents[stage],
                     "tasks": sorted(tasks[stage], key=lambda task: task["id"]),
                     **summarize(tasks[stage])}
                    for stage in stages
                ]
                sample.update(summarize([task for stage in stages for task in tasks[stage]]))


def state_summary(spark):
    base = spark.sparkContext.uiWebUrl
    parsed = urlsplit(base)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
        raise RuntimeError("Spark UI must bind to the loopback interface")
    prefix = base.rstrip("/") + "/api/v1/applications/" + quote(spark.sparkContext.applicationId, safe="")
    opener = build_opener(ProxyHandler({}))

    def select(path, keys):
        with opener.open(f"{prefix}/{path}", timeout=10) as response:
            return [{key: item[key] for key in keys if key in item} for item in json.load(response)]

    jobs = select("jobs", ("jobId", "status", "stageIds", "numTasks"))
    stages = select("stages", ("stageId", "attemptId", "status", "numTasks", "numCompleteTasks"))
    executors = select("executors", (
        "id", "totalCores", "totalTasks", "completedTasks", "totalGCTime", "memoryUsed", "maxMemory"))
    assert jobs and stages and len(executors) == 1 and executors[0]["id"] == "driver"
    return {"source": "Spark UI REST API on loopback", "jobs": jobs, "stages": stages, "executors": executors}


def leaf_files(plan):
    leaves = plan.collectLeaves()
    metrics = []
    for index in range(leaves.size()):
        metric = leaves.apply(index).metrics().get("numFiles")
        if metric.isDefined():
            metrics.append(metric.get().value())
    return sum(metrics) if metrics else None


def measure(spark, experiment_id, title, cases, *, canonical=None, cache_build_ms=None):
    experiment = {"id": experiment_id, "title": title, "parity": True}
    if cache_build_ms is not None:
        experiment["cache_build_ms"] = cache_build_ms
    for variant, (label, _build, _required) in cases.items():
        experiment[variant] = {"label": label, "plan": "", "samples": []}
    order = ["baseline", "optimized", "baseline", "optimized", "optimized", "baseline", "baseline", "optimized"]
    expected = None
    for index, variant in enumerate(order):
        _, build, required = cases[variant]
        query = build()
        group = f"{experiment_id}-{index}"
        spark.sparkContext.setJobGroup(group, group)
        started = perf_counter()
        try:
            rows = sorted(tuple(row) for row in query.collect())
            elapsed = round((perf_counter() - started) * 1000, 2)
        finally:
            for prop in ("spark.jobGroup.id", "spark.job.description", "spark.job.interruptOnCancel"):
                spark.sparkContext.setLocalProperty(prop, None)
        data = canonical(rows) if canonical else rows
        if expected is None:
            expected = data
            assert expected
        assert data == expected, f"Output mismatch for {experiment_id}/{variant}"
        physical = query._jdf.queryExecution().executedPlan()
        plan = physical.toString()
        assert required in plan, f"Expected {required} in {experiment_id}/{variant}\n{plan}"
        if index >= 2:
            experiment[variant]["plan"] = plan
            sample = {"elapsed_ms": elapsed, "group": group}
            if experiment_id == "pruning":
                sample["scan_files"] = leaf_files(physical)
                expected_files = 4 if variant == "baseline" else 1
                assert sample["scan_files"] == expected_files, sample
            if experiment_id == "repartition":
                sample["partition_rows"] = [row[1] for row in rows]
            experiment[variant]["samples"].append(sample)
    return experiment


def run_experiments(spark, root, count):
    fact = spark.range(count, numPartitions=PARTITIONS).select(
        "id",
        F.when(F.col("id") % 10 < 8, 0).otherwise(F.col("id") % DIMENSION).alias("key"),
        (F.col("id") % 137).alias("points"),
    )
    dimension = spark.range(DIMENSION, numPartitions=2).selectExpr("id AS key", "id % 7 AS segment")

    def totals(frame):
        return frame.groupBy("segment").agg(F.count("*").alias("events"), F.sum("points").alias("points"))

    def joined(hint):
        return totals(fact.join(dimension.hint(hint), "key"))

    def salted():
        salted_fact = fact.withColumn("salt", F.when(F.col("key") == 0, (F.col("id") % PARTITIONS).cast("int")).otherwise(0))
        salted_dim = dimension.withColumn("salts", F.when(F.col("key") == 0, F.sequence(F.lit(0), F.lit(PARTITIONS - 1)))
                                          .otherwise(F.array(F.lit(0))))
        salted_dim = salted_dim.select("key", "segment", F.explode("salts").alias("salt"))
        return totals(salted_fact.join(salted_dim.hint("merge"), ["key", "salt"]))

    experiments = []

    def capture(experiment):
        print(f"Measured {experiment['id']}", flush=True)
        experiments.append(experiment)

    capture(measure(spark, "join", "Sort merge vs broadcast", {
        "baseline": ("Sort merge", lambda: joined("merge"), "SortMergeJoin"),
        "optimized": ("Broadcast hash", lambda: joined("broadcast"), "BroadcastHashJoin"),
    }))
    capture(measure(spark, "salting", "Hot key vs salted hot key", {
        "baseline": ("Unsalted sort merge", lambda: joined("merge"), "SortMergeJoin"),
        "optimized": ("Salted sort merge", salted, "SortMergeJoin"),
    }))

    def adaptive(enabled):
        spark.conf.set("spark.sql.adaptive.enabled", str(enabled).lower())
        return joined("merge")

    capture(measure(spark, "aqe", "Static vs adaptive skew join", {
        "baseline": ("AQE off", lambda: adaptive(False), "SortMergeJoin"),
        "optimized": ("AQE skew split", lambda: adaptive(True), "AQEShuffleRead skewed"),
    }))
    spark.conf.set("spark.sql.adaptive.enabled", "false")

    def hashed():
        return fact.selectExpr("key % 7 AS segment",
                               "ascii(substr(sha2(concat(repeat('x', 128), cast(id AS STRING)), 256), 2, 1)) AS points")

    cached = hashed().cache()
    start = perf_counter()
    assert cached.count() == count
    build_ms = round((perf_counter() - start) * 1000, 2)

    # Use an equivalent projection with a distinct logical plan so Spark does not substitute the cache.
    def uncached():
        fresh = spark.range(count, numPartitions=PARTITIONS)
        return fresh.selectExpr(
            f"(case when id % 10 < 8 then 0 else id % {DIMENSION} end) % 7 AS segment",
            "ascii(substr(sha2(concat(repeat('x', 128), cast(id AS STRING)), 256), 2, 1)) AS points",
        )

    cache_experiment = measure(spark, "cache", "Recompute vs reuse cache", {
        "baseline": ("Recompute hash", lambda: totals(uncached()), "sha2"),
        "optimized": ("Reuse materialized cache", lambda: totals(cached), "InMemoryTableScan"),
    }, cache_build_ms=build_ms)
    assert "InMemoryTableScan" not in cache_experiment["baseline"]["plan"]
    capture(cache_experiment)
    cached.unpersist(blocking=True)

    def by_partition(frame):
        return frame.select(F.spark_partition_id().alias("partition"), "id", "points").groupBy("partition").agg(
            F.count("*"), F.sum("id"), F.sum("points"))

    capture(measure(spark, "repartition", "Repartition vs coalesce", {
        "baseline": ("Repartition to four", lambda: by_partition(fact.repartition(4)), "RoundRobinPartitioning(4)"),
        "optimized": ("Coalesce to four", lambda: by_partition(fact.coalesce(4)), "Coalesce 4"),
    }, canonical=lambda rows: tuple(sum(row[index] for row in rows) for index in (1, 2, 3))))

    files = str(root / "partitioned-fact")
    # Four keys routed to four files using one partitioned writer task.
    fact.selectExpr("id", "points", "cast(id % 4 as int) AS day").coalesce(1).write.partitionBy("day").parquet(files)

    def daily(filter_day):
        frame = spark.read.parquet(files)
        if filter_day:
            frame = frame.where("day = 0")
        return frame.groupBy("day").agg(F.count("*"), F.sum("id"), F.sum("points"))

    capture(measure(spark, "pruning", "All partitions vs partition pruning", {
        "baseline": ("Aggregate all days", lambda: daily(False), "PartitionFilters: []"),
        "optimized": ("Filter one day first", lambda: daily(True), "PartitionFilters: [isnotnull"),
    }, canonical=lambda rows: [row for row in rows if row[0] == 0]))
    return experiments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rows", type=int, default=200000)
    parser.add_argument("--ui-seconds", type=int, default=0,
                        help="Keep the loopback Spark UI alive for up to 120 seconds after the run")
    args = parser.parse_args()
    if not 100000 <= args.rows <= 2000000 or not 0 <= args.ui_seconds <= 120:
        parser.error("Expected rows between 100000 and 2000000 and ui-seconds between 0 and 120")
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    with TemporaryDirectory(prefix="studio-spark-execution-") as directory:
        root = Path(directory).resolve()
        logs = root / "logs"
        logs.mkdir()
        spark = isolated_spark(root, logs)
        try:
            print(f"Spark UI: {spark.sparkContext.uiWebUrl}", flush=True)
            experiments = run_experiments(spark, root, args.rows)
            evidence = {
                "execution": "local_spark",
                "generated_utc": datetime.now(timezone.utc).isoformat(),
                "spark": spark.version,
                "environment": f"{platform.system()} {platform.machine()} · local[2]",
                "workload": {"rows": args.rows, "dimension_rows": DIMENSION, "partitions": PARTITIONS},
                "experiments": experiments,
                "ui": state_summary(spark),
            }
            if args.ui_seconds:
                print(f"Leaving the Spark UI open for {args.ui_seconds} seconds", flush=True)
                sleep(args.ui_seconds)
        finally:
            spark.stop()
        telemetry(experiments, logs)
    for experiment in experiments:
        for variant in ("baseline", "optimized"):
            # Keep the executed physical filter and operator details, and redact any temporary path.
            experiment[variant]["plan"] = re.sub(r"file:/[^\]]+", "file:<temporary>", experiment[variant]["plan"])
    args.output.write_text(json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Verified evidence written to {args.output}")


if __name__ == "__main__":
    main()
