"""Measure synthetic joins and Delta table maintenance in a temporary local Spark app."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import platform
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from delta import configure_spark_with_delta_pip
from delta.tables import DeltaTable
from pyspark.sql import SparkSession, functions as F


STRATEGIES = {"baseline": ("merge", "SortMergeJoin"), "optimized": ("broadcast", "BroadcastHashJoin")}


def task_metrics(tasks):
    durations = sorted(task["Task Info"]["Finish Time"] - task["Task Info"]["Launch Time"] for task in tasks)
    if not durations:
        raise ValueError("No successful task telemetry found for a measured action")
    values = [task["Task Metrics"] for task in tasks]
    return {
        "task_count": len(tasks),
        "task_p50_ms": durations[math.ceil(len(durations) * .50) - 1],
        "task_p95_ms": durations[math.ceil(len(durations) * .95) - 1],
        "task_p99_ms": durations[math.ceil(len(durations) * .99) - 1],
        "shuffle_read_bytes": sum(
            metrics.get("Shuffle Read Metrics", {}).get("Local Bytes Read", 0)
            + metrics.get("Shuffle Read Metrics", {}).get("Remote Bytes Read", 0) for metrics in values
        ),
        "shuffle_write_bytes": sum(
            metrics.get("Shuffle Write Metrics", {}).get("Shuffle Bytes Written", 0) for metrics in values
        ),
        "peak_task_memory_bytes": max(metrics.get("Peak Execution Memory", 0) for metrics in values),
        "memory_spill_bytes": sum(metrics.get("Memory Bytes Spilled", 0) for metrics in values),
        "disk_spill_bytes": sum(metrics.get("Disk Bytes Spilled", 0) for metrics in values),
    }


def join_benchmark(spark, rows):
    fact = spark.range(rows, numPartitions=8).select(
        F.when(F.col("id") % 10 < 8, 0).otherwise(F.col("id") % 1000).alias("key"),
        (F.col("id") % 137).alias("points"),
    )
    dimension = spark.range(1000, numPartitions=2).selectExpr("id AS key", "id % 7 AS segment")
    results = {name: {"join_operator": operator, "plan": "", "samples": []}
               for name, (_, operator) in STRATEGIES.items()}
    expected = None
    # First invocation of each plan warms the JVM. Then alternate order in pairs.
    order = ["baseline", "optimized", "baseline", "optimized", "optimized", "baseline", "baseline", "optimized"]
    for index, name in enumerate(order):
        hint, operator = STRATEGIES[name]
        query = (fact.join(dimension.hint(hint), "key")
                 .groupBy("segment").agg(F.sum("points").alias("points"), F.count("*").alias("events")))
        group = f"join-{index}"
        spark.sparkContext.setJobGroup(group, group)
        started = perf_counter()
        try:
            output = sorted(tuple(row) for row in query.collect())
        finally:
            for property_name in (
                "spark.jobGroup.id", "spark.job.description", "spark.job.interruptOnCancel"
            ):
                spark.sparkContext.setLocalProperty(property_name, None)
        elapsed = round((perf_counter() - started) * 1000, 2)
        if expected is None:
            expected = output
        assert output == expected
        assert sum(row[2] for row in output) == rows
        plan = query._jdf.queryExecution().executedPlan().toString()
        assert operator in plan, plan
        if index >= 2:
            results[name]["plan"] = plan
            results[name]["samples"].append({"elapsed_ms": elapsed, "group": group})
    return results


def attach_telemetry(runs, event_path):
    events = []
    for path in event_path.iterdir():
        if path.is_file() and not path.name.startswith("."):
            with path.open(encoding="utf-8") as stream:
                events.extend(json.loads(line) for line in stream)
    stages_for_group = defaultdict(set)
    jobs_by_group = defaultdict(set)
    stages = {}
    tasks = defaultdict(list)
    for event in events:
        event_type = event["Event"]
        if event_type == "SparkListenerJobStart":
            group = (event.get("Properties") or {}).get("spark.jobGroup.id")
            if group:
                stages_for_group[group].update(event["Stage IDs"])
                jobs_by_group[group].add(event["Job ID"])
        elif event_type == "SparkListenerStageCompleted":
            stage = event["Stage Info"]
            stages[stage["Stage ID"]] = stage
        elif (event_type == "SparkListenerTaskEnd"
              and event["Task End Reason"]["Reason"] == "Success"):
            tasks[event["Stage ID"]].append(event)
    for run in runs.values():
        for sample in run["samples"]:
            group = sample.pop("group")
            stage_ids = sorted(stage for stage in stages_for_group[group] if tasks[stage])
            sample["job_ids"] = sorted(jobs_by_group[group])
            sample["stages"] = [
                {"id": stage, "parent_ids": stages[stage]["Parent IDs"], **task_metrics(tasks[stage])}
                for stage in stage_ids
            ]
            sample.update(task_metrics([task for stage in stage_ids for task in tasks[stage]]))


def table_files(spark, table_path, filter_day=False):
    query = spark.read.format("delta").load(table_path)
    if filter_day:
        query = query.where("day = 0")
    query = query.select("_metadata.file_path", "id", "points")
    records = query.collect()
    paths = {row[0] for row in records}
    totals = sum(row[2] for row in records)
    return len(paths), len(records), totals, query._jdf.queryExecution().executedPlan().toString()


def delta_exercise(spark, root):
    table_path = str(root / "events")
    source = spark.range(400, numPartitions=4).selectExpr("id", "id % 2 AS day", "id % 137 AS points")
    source.write.format("delta").partitionBy("day").save(table_path)
    table = DeltaTable.forPath(spark, table_path)
    before, count, points, _ = table_files(spark, table_path)
    assert before >= 4 and count == 400
    table.optimize().executeCompaction().collect()
    after, compacted_count, compacted_points, _ = table_files(spark, table_path)
    assert after < before and (compacted_count, compacted_points) == (count, points)
    scan_files, scan_count, _, plan = table_files(spark, table_path, filter_day=True)
    assert 0 < scan_files < after and scan_count == 200 and "PartitionFilters:" in plan
    patch = spark.range(1).selectExpr("id", "99L AS points")
    (table.alias("target").merge(patch.alias("patch"), "target.id = patch.id AND target.day = 0")
     .whenMatchedUpdate(set={"points": "patch.points"}).execute())
    first = spark.read.format("delta").option("versionAsOf", 0).load(table_path).where("id = 0").first()
    latest = spark.read.format("delta").load(table_path).where("id = 0").first()
    assert (first.points, latest.points) == (0, 99)
    history = [{"version": row.version, "operation": row.operation, "operation_metrics": row.operationMetrics}
               for row in table.history().collect()]
    assert [row["operation"] for row in history] == ["MERGE", "OPTIMIZE", "WRITE"]
    log_dir = Path(table_path) / "_delta_log"
    transactions = []
    for file in sorted(log_dir.glob("[0-9]*.json")):
        actions = [next(iter(json.loads(line))) for line in file.read_text(encoding="utf-8").splitlines()]
        transactions.append({"version": int(file.stem), "actions": {key: actions.count(key) for key in sorted(set(actions))}})
    assert [row["version"] for row in transactions] == [0, 1, 2]
    return {"files_before": before, "files_after": after, "files_with_partition_filter": scan_files,
            "rows": count, "rows_with_partition_filter": scan_count, "time_travel_points": first.points,
            "latest_points": latest.points, "history": history, "transactions": transactions,
            "partition_filter_plan": next(line.split("PartitionFilters:", 1)[1].split(", PushedFilters:", 1)[0].strip()
                                          for line in plan.splitlines() if "PartitionFilters:" in line)}


def isolated_spark(root, event_path):
    for variable in ("SPARK_REMOTE", "SPARK_CONNECT_MODE_ENABLED", "SPARK_HOME", "PYSPARK_PYTHON",
                     "PYSPARK_GATEWAY_PORT", "PYSPARK_GATEWAY_SECRET", "PYSPARK_SUBMIT_ARGS", "SPARK_CONF_DIR",
                     "SPARK_LOCAL_DIRS", "HADOOP_CONF_DIR"):
        os.environ.pop(variable, None)
    os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
    os.environ["PYSPARK_PYTHON"] = sys.executable
    builder = SparkSession.builder
    for key, value in {
        "spark.master": "local[2]",
        "spark.app.name": "Studio Performance Lab",
        "spark.driver.host": "127.0.0.1",
        "spark.driver.bindAddress": "127.0.0.1",
        "spark.ui.enabled": "false",
        "spark.ui.showConsoleProgress": "false",
        "spark.hadoop.fs.defaultFS": "file:///",
        "spark.local.dir": str(root / "local"),
        "spark.sql.warehouse.dir": str(root / "warehouse"),
        "spark.sql.shuffle.partitions": "8",
        "spark.sql.adaptive.enabled": "false",
        "spark.sql.autoBroadcastJoinThreshold": "-1",
        "spark.sql.extensions": "io.delta.sql.DeltaSparkSessionExtension",
        "spark.sql.catalog.spark_catalog": "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        "spark.databricks.delta.snapshotPartitions": "2",
        "spark.eventLog.enabled": "true",
        "spark.eventLog.compress": "false",
        "spark.eventLog.rolling.enabled": "false",
        "spark.eventLog.dir": event_path.as_uri(),
    }.items():
        builder = builder.config(key, value)
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rows", type=int, default=200000)
    parser.add_argument("--joins-only", action="store_true")
    args = parser.parse_args()
    if args.rows < 1000:
        parser.error("--rows must be at least 1000")
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    with TemporaryDirectory(prefix="studio-performance-") as directory:
        root = Path(directory).resolve()
        event_path = root / "logs"
        event_path.mkdir()
        spark = isolated_spark(root, event_path)
        try:
            evidence = {
                "execution": "local_spark",
                "generated_utc": datetime.now(timezone.utc).isoformat(),
                "environment": f"{platform.system()} {platform.machine()} · local[2]",
                "spark": spark.version,
                "delta": version("delta-spark"),
                "rows": args.rows,
                "runs": join_benchmark(spark, args.rows),
                "delta_exercise": None if args.joins_only else delta_exercise(spark, root),
            }
        finally:
            spark.stop()
        attach_telemetry(evidence["runs"], event_path)
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for name, run in evidence["runs"].items():
        print(name, [sample["elapsed_ms"] for sample in run["samples"]])
    print(f"Verified evidence written to {args.output}")


if __name__ == "__main__":
    main()
