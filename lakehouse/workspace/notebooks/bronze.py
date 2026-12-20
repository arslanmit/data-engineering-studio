# Databricks notebook source
from pyspark.sql.functions import col
from pyspark.sql.types import LongType, StringType, StructField, StructType

dbutils.widgets.text("schema", "")
dbutils.widgets.text("volume", "")
schema = dbutils.widgets.get("schema")
volume = dbutils.widgets.get("volume")

# The job restricts schema to a lab namespace. The volume must already exist.
catalog, namespace = schema.split(".")
root = f"/Volumes/{catalog}/{namespace}/{volume}"
contract = StructType([
    StructField("event_id", StringType()),
    StructField("player_id", StringType()),
    StructField("event_time", StringType()),
    StructField("coins", LongType()),
])

incoming = (
    spark.readStream.format("cloudFiles")
    .schema(contract)
    .option("cloudFiles.format", "json")
    .option("cloudFiles.schemaLocation", f"{root}/schema/bronze")
    .option("cloudFiles.schemaEvolutionMode", "rescue")
    .option("rescuedDataColumn", "_rescued_data")
    .load(f"{root}/incoming")
    .select("*", col("_metadata.file_path").alias("source_file"))
)
query = (
    incoming.writeStream.format("delta")
    .option("checkpointLocation", f"{root}/checkpoints/bronze")
    .trigger(availableNow=True)
    .toTable(f"{schema}.bronze_events")
)
query.awaitTermination()
