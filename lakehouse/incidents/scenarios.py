"""Run synthetic Spark incident scenarios inside the bounded lab container."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from py4j.protocol import Py4JJavaError
from pyspark import TaskContext
from pyspark.sql import SparkSession, functions as F


def evidence(case_id, title, trigger, observed, recovery, metrics):
    return dict(id=case_id, title=title, status="passed", trigger=trigger,
                observed=observed, recovery=recovery, metrics=metrics)


def timed_partition(rows, delay):
    start = time.perf_counter()
    context = TaskContext.get()
    values = list(rows)
    if context.partitionId() == 1:
        time.sleep(delay)
    yield context.partitionId(), len(values), round(1000 * (time.perf_counter() - start))


def slow_task(spark):
    source = spark.sparkContext.parallelize(range(40), 4)
    baseline = sorted(source.mapPartitions(lambda rows: timed_partition(rows, 0)).collect())
    delayed = sorted(source.mapPartitions(lambda rows: timed_partition(rows, 1.2)).collect())
    assert [(part, count) for part, count, _ in delayed] == [(part, count) for part, count, _ in baseline]
    assert delayed[1][2] >= 1100 and delayed[1][2] > baseline[1][2] + 1000
    return evidence(
        "slow-task", "Slow partition",
        "Sleep for 1.2 seconds in Spark partition 1.",
        "Successful Spark tasks returned partition-local timings. Partition 1 became a straggler.",
        "All four partitions returned their expected row counts.",
        {"baseline_ms": [row[2] for row in baseline], "injected_ms": [row[2] for row in delayed],
         "rows": sum(row[1] for row in delayed)},
    )


def lost_shuffle(spark, scratch):
    work = (spark.sparkContext.parallelize(range(80), 4)
            .map(lambda i: (i % 4, i))
            .reduceByKey(lambda left, right: left + right, numPartitions=4))
    baseline = sorted(work.collect())
    data_files = sorted(scratch.glob("blockmgr-*/*/shuffle_*.data"))
    assert data_files, "No shuffle output was materialized"
    removed = data_files[-1]
    assert removed.is_file()
    removed.unlink()
    assert sorted(work.collect()) == baseline
    return evidence(
        "shuffle-loss", "Missing shuffle data",
        "Remove one synthetic shuffle data file after a successful action and repeat the action.",
        "Spark recorded a fetch failure for the missing block.",
        "Spark recomputed the shuffle and returned identical per-key sums.",
        {"files_removed": 1, "result_keys": len(baseline), "sum": sum(v for _, v in baseline)},
    )


def heap_limit(spark):
    maximum = spark._jvm.java.lang.Runtime.getRuntime().maxMemory()
    requested = maximum + 8 * 1024 * 1024
    assert requested < 600 * 1024 * 1024
    try:
        spark._jvm.java.nio.ByteBuffer.allocate(requested)
    except Py4JJavaError as exc:
        assert exc.java_exception.getClass().getName() == "java.lang.OutOfMemoryError", exc
    else:
        raise AssertionError("Expected a heap OutOfMemoryError")
    rows = spark.range(8).agg(F.sum("id")).first()[0]
    assert rows == 28
    return evidence(
        "heap-oom", "JVM heap allocation failure",
        "Request a single driver-heap buffer larger than the JVM maximum.",
        "The driver JVM threw java.lang.OutOfMemoryError.",
        "A subsequent Spark aggregation in the same driver returned 28.",
        {"max_heap_bytes": maximum, "requested_bytes": requested, "recovery_sum": rows},
    )


def replace_executor(spark):
    context = spark.sparkContext._jsc.sc()
    query = spark.range(80, numPartitions=4).selectExpr("id", "id * 3 AS points")
    baseline = sorted(query.collect())
    assert [(r.id, r.points) for r in baseline] == [(i, i * 3) for i in range(80)]
    executor = context.getExecutorIds().head()
    assert context.killAndReplaceExecutor(executor)
    deadline = time.monotonic() + 70
    while time.monotonic() < deadline:
        active = context.getExecutorIds()
        if not active.isEmpty() and active.head() != executor:
            replacement = active.head()
            break
        time.sleep(0.2)
    else:
        raise TimeoutError("Spark did not register a replacement executor")
    assert sorted(query.collect()) == baseline
    return evidence(
        "executor-loss", "Executor replacement",
        "Ask the standalone scheduler to kill and replace the disposable executor after a complete action.",
        "Spark removed the original executor and registered another executor.",
        "The replacement executor returned the same 80 scored events.",
        {"removed_executor": executor, "replacement_executor": replacement, "result_rows": len(baseline)},
    )


def checkpoint_worker(root, run_number):
    case_root = root / f"run-{run_number}"
    case_root.mkdir()
    spark, _, _ = build_spark(case_root, "local")
    try:
        source = spark.readStream.schema("event_id int").json(str(root / "incoming"))
        query = (source.writeStream.format("parquet")
                 .option("checkpointLocation", str(root / "checkpoint"))
                 .trigger(availableNow=True).start(str(root / "output")))
        assert query.awaitTermination(80), "Streaming query did not finish within 80 seconds"
        actual = sorted(row.event_id for row in spark.read.parquet(str(root / "output")).collect())
        return dict(spark=spark.version, query_id=str(query.id), run_id=str(query.runId), rows=actual)
    finally:
        spark.stop()


def checkpoint_restart():
    with TemporaryDirectory(prefix="studio-checkpoint-") as temp:
        root = Path(temp)
        incoming = root / "incoming"
        incoming.mkdir()
        passes = []
        for run_number, event_ids in enumerate(((1, 2), (3, 4))):
            (incoming / f"batch-{run_number}.json").write_text(
                "".join(json.dumps({"event_id": event_id}) + "\n" for event_id in event_ids))
            # Each Python child starts and stops a different Spark driver JVM.
            result = subprocess.run(
                [sys.executable, "-IBu", __file__, "checkpoint-worker", temp, str(run_number)],
                text=True, capture_output=True, timeout=115)
            if result.returncode:
                raise RuntimeError(result.stderr[-6000:])
            passes.append(json.loads(result.stdout.splitlines()[-1]))
        first, second = passes
        assert first["query_id"] == second["query_id"]
        assert first["run_id"] != second["run_id"]
        assert first["rows"] == [1, 2] and second["rows"] == [1, 2, 3, 4]
        case = evidence(
            "checkpoint-restart", "Checkpoint restart across driver JVMs",
            "Stop a streaming driver after its first committed batch. Start a fresh driver against the same checkpoint and file sink.",
            "The second driver opened the same query ID with a new run ID.",
            "Only the new file was appended. The Parquet sink contained each of four event IDs once.",
            {"rows_before": first["rows"], "rows_after": second["rows"], "driver_runs": 2,
             "same_query_id": True},
        )
        print("INCIDENTS_EVIDENCE " + json.dumps({"spark": second["spark"], "cases": [case]}), flush=True)


def build_spark(root, case):
    logs = root / "logs"
    logs.mkdir()
    scratch = root / "scratch"
    scratch.mkdir()
    master = "local-cluster[1,1,512]" if case == "executor" else "local[2]"
    spark = (SparkSession.builder.master(master).appName("Studio incident lab")
             .config("spark.driver.memory", "512m")
             .config("spark.executor.memory", "512m")
             .config("spark.driver.host", "127.0.0.1")
             .config("spark.driver.bindAddress", "127.0.0.1")
             .config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", 4)
             .config("spark.sql.parquet.compression.codec", "uncompressed")
             .config("spark.sql.adaptive.enabled", "false")
             .config("spark.local.dir", str(scratch))
             .config("spark.eventLog.enabled", "true")
             .config("spark.eventLog.compress", "false")
             .config("spark.eventLog.dir", logs.as_uri())
             .config("spark.hadoop.fs.defaultFS", "file:///")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark, logs, scratch


def verify_events(rows, cases):
    for case in cases:
        metrics = case["metrics"]
        if case["id"] == "shuffle-loss":
            failures = [row for row in rows if row["Event"] == "SparkListenerTaskEnd"
                        and row["Task End Reason"]["Reason"] == "FetchFailed"]
            assert failures, "Spark never emitted a FetchFailed event"
            metrics["fetch_failed_events"] = len(failures)
            metrics["failed_stage_id"] = failures[0]["Stage ID"]
        if case["id"] == "executor-loss":
            assert any(row["Event"] == "SparkListenerExecutorRemoved" and
                       row["Executor ID"] == metrics["removed_executor"] for row in rows)
            assert any(row["Event"] == "SparkListenerExecutorAdded" and
                       row["Executor ID"] == metrics["replacement_executor"] for row in rows)
            assert any(row["Event"] == "SparkListenerTaskEnd" and row["Task End Reason"]["Reason"] == "Success"
                       and row["Task Info"]["Executor ID"] == metrics["replacement_executor"] for row in rows)


def run(case):
    with TemporaryDirectory(prefix="studio-incidents-") as temp:
        spark, logs, scratch = build_spark(Path(temp), case)
        try:
            cases = ([replace_executor(spark)] if case == "executor"
                     else [slow_task(spark), lost_shuffle(spark, scratch), heap_limit(spark)])
            version = spark.version
        finally:
            spark.stop()
        events = [json.loads(line) for path in logs.rglob("*")
                  if path.is_file() and not path.name.startswith(".")
                  and (path.parent == logs or path.name.startswith("events_"))
                  for line in path.read_text().splitlines() if line.startswith("{")]
        assert events
        verify_events(events, cases)
        print("INCIDENTS_EVIDENCE " + json.dumps({"spark": version, "cases": cases}), flush=True)


if __name__ == "__main__":
    scope = sys.argv[1]
    if scope == "checkpoint":
        checkpoint_restart()
    elif scope == "checkpoint-worker":
        print(json.dumps(checkpoint_worker(Path(sys.argv[2]), int(sys.argv[3]))))
    else:
        run(scope)
