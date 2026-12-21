# Databricks notebook source
"""Manual synthetic investigation. Use a dedicated training session."""
from pyspark.sql import functions as F

events = spark.range(0, 200000, 1, 8).select(
    "id", F.when(F.col("id") % 10 < 8, 0).otherwise(F.col("id") % 1000).alias("player")
)
hot = events.repartition(8, "player")
salted = events.withColumn(
    "salt", F.when(F.col("player") == 0, F.col("id") % 8).otherwise(0)
).repartition(8, "player", "salt")


def distribution(df):
    return df.select(F.spark_partition_id().alias("partition")).groupBy("partition").count()


# COMMAND ----------

for frame in (hot, salted):
    distribution(frame).orderBy("partition").show()
    distribution(frame).explain("formatted")

# COMMAND ----------

expected = hot.groupBy("player").count()
partial = salted.groupBy("player", "salt").count()
actual = partial.groupBy("player").agg(F.sum("count").alias("count"))
assert expected.exceptAll(actual).isEmpty() and actual.exceptAll(expected).isEmpty()
