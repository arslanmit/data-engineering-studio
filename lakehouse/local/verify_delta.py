"""Exercise Delta transactions and streaming replay using disposable local files."""

import json
import os
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from delta import configure_spark_with_delta_pip
from delta.tables import DeltaTable
from pyspark.errors import StreamingQueryException
from pyspark.sql import SparkSession, Window, functions as F


SCHEMA = "event_id STRING, player STRING, revision INT, points INT"
INJECTED_FAILURE = "simulated stop after Silver MERGE, before the batch commits"


def write_input(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def run_available_now(writer, checkpoint):
    query = writer.option("checkpointLocation", str(checkpoint)).trigger(availableNow=True).start()
    try:
        if not query.awaitTermination(120):
            raise TimeoutError(f"stream did not complete within 120 seconds: {checkpoint.name}")
        return query.id
    finally:
        if query.isActive:
            query.stop()


def exercise(spark, root):
    inbox = root / "inbox"
    inbox.mkdir()
    bronze_path = str(root / "bronze")
    silver_path = str(root / "silver")
    bronze_checkpoint = root / "bronze-checkpoint"
    silver_checkpoint = root / "silver-checkpoint"

    def ingest():
        incoming = spark.readStream.schema(SCHEMA).json(str(inbox))
        return run_available_now(incoming.writeStream.format("delta").option("path", bronze_path), bronze_checkpoint)

    valid_row = (
        F.col("event_id").isNotNull()
        & F.col("player").isNotNull()
        & F.col("revision").isNotNull()
        & (F.col("revision") > 0)
        & F.col("points").isNotNull()
        & (F.col("points") >= 0)
    )
    attempts = []

    def merge_batch(batch, batch_id, inject_failure):
        attempts.append(int(batch_id))
        target = DeltaTable.forPath(spark, silver_path)
        # The contract requires one payload for each event ID and revision.
        by_latest = Window.partitionBy("event_id").orderBy(F.col("revision").desc())
        validated = (batch.filter(valid_row)
                     .withColumn("rank", F.row_number().over(by_latest))
                     .filter(F.col("rank") == 1).drop("rank"))
        (target.alias("target")
         .merge(validated.alias("incoming"), "target.event_id = incoming.event_id")
         .whenMatchedUpdateAll(condition="incoming.revision > target.revision")
         .whenNotMatchedInsertAll()
         .execute())
        if inject_failure:
            raise RuntimeError(INJECTED_FAILURE)

    def update_silver(inject_failure=False):
        bronze = spark.readStream.format("delta").load(bronze_path)
        writer = bronze.writeStream.foreachBatch(
            lambda batch, batch_id: merge_batch(batch, batch_id, inject_failure)
        )
        return run_available_now(writer, silver_checkpoint)

    def silver_rows(version_as_of=None):
        reader = spark.read.format("delta")
        if version_as_of is not None:
            reader = reader.option("versionAsOf", version_as_of)
        return [tuple(row) for row in reader.load(silver_path)
                .select("event_id", "revision", "points").orderBy("event_id").collect()]

    spark.createDataFrame([], SCHEMA).write.format("delta").save(silver_path)
    write_input(inbox / "01.json", [
        dict(event_id="e1", player="p1", revision=1, points=3),
        dict(event_id="e2", player="p2", revision=1, points=7),
        dict(event_id="e0", player="p0", revision=1, points=-1),
    ])
    bronze_id = ingest()
    silver_id = update_silver()
    silver_v1 = DeltaTable.forPath(spark, silver_path).history(1).select("version").first()[0]
    first = [("e1", 1, 3), ("e2", 1, 7)]
    assert silver_rows() == first

    write_input(inbox / "02.json", [
        dict(event_id="e1", player="p1", revision=2, points=5),
        dict(event_id="e1", player="p1", revision=1, points=3),
        dict(event_id="e3", player="p1", revision=1, points=11),
    ])
    assert ingest() == bronze_id
    assert ingest() == bronze_id
    bronze = spark.read.format("delta").load(bronze_path)
    assert bronze.count() == 6
    rejected_rows = bronze.filter(~valid_row).select("event_id").collect()
    assert [row.event_id for row in rejected_rows] == ["e0"]

    try:
        update_silver(inject_failure=True)
    except StreamingQueryException as error:
        if INJECTED_FAILURE not in str(error):
            raise
    else:
        raise AssertionError("expected the post-MERGE streaming failure")
    failed_batch = attempts[-1]
    expected = [("e1", 2, 5), ("e2", 1, 7), ("e3", 1, 11)]
    assert silver_rows() == expected

    assert update_silver() == silver_id
    assert attempts[-1] == failed_batch
    assert silver_rows() == expected
    assert silver_rows(silver_v1) == first

    evolved = (spark.createDataFrame([("e4", "p2", 1, 2)], SCHEMA)
               .withColumn("country", F.lit("DE")))
    evolved.write.format("delta").mode("append").option("mergeSchema", "true").save(silver_path)
    silver = spark.read.format("delta").load(silver_path)
    assert [tuple(row) for row in silver.select("event_id", "country").orderBy("event_id").collect()] == [
        ("e1", None), ("e2", None), ("e3", None), ("e4", "DE"),
    ]
    silver.createOrReplaceTempView("silver_events")
    gold_path = str(root / "gold")
    (spark.sql("SELECT player, COUNT(*) AS events, SUM(points) AS points FROM silver_events GROUP BY player")
     .write.format("delta").save(gold_path))
    gold = [tuple(row) for row in spark.read.format("delta").load(gold_path).orderBy("player").collect()]
    assert gold == [("p1", 2, 16), ("p2", 2, 9)]

    return dict(
        execution="local_spark_delta", spark=spark.version, delta=version("delta-spark"),
        bronze_rows=6, rejected_rows=len(rejected_rows), replayed_batch=failed_batch,
        silver_time_travel_version=silver_v1, silver_rows=4, gold=gold,
    )


def main():
    if not __debug__:
        raise RuntimeError("run with Python assertions enabled")
    # Clear environment settings that can redirect Spark to an existing service or gateway.
    for setting in ("SPARK_REMOTE", "SPARK_CONNECT_MODE_ENABLED", "PYSPARK_GATEWAY_PORT",
                    "PYSPARK_GATEWAY_SECRET", "SPARK_HOME", "PYSPARK_SUBMIT_ARGS", "SPARK_CONF_DIR",
                    "SPARK_LOCAL_DIRS", "HADOOP_CONF_DIR"):
        os.environ.pop(setting, None)
    os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
    os.environ["PYSPARK_PYTHON"] = sys.executable
    with TemporaryDirectory(prefix="studio-delta-") as temporary:
        root = Path(temporary).resolve()
        builder = (
            SparkSession.builder.master("local[2]").appName("Studio Local Delta Lab")
            .config("spark.driver.host", "127.0.0.1")
            .config("spark.driver.bindAddress", "127.0.0.1")
            .config("spark.ui.enabled", "false")
            .config("spark.hadoop.fs.defaultFS", "file:///")
            .config("spark.sql.session.timeZone", "UTC")
            .config("spark.sql.shuffle.partitions", "2")
            .config("spark.databricks.delta.snapshotPartitions", "2")
            .config("spark.sql.warehouse.dir", str(root / "warehouse"))
            .config("spark.local.dir", str(root / "spark-local"))
            .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
            .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        )
        spark = configure_spark_with_delta_pip(builder).getOrCreate()
        spark.sparkContext.setLogLevel("ERROR")
        try:
            result = exercise(spark, root)
        finally:
            spark.stop()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
