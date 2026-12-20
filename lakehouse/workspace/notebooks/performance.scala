// Databricks notebook source
// Manual exercise on synthetic data. No scheduled task or writes.
import org.apache.spark.sql.functions.{broadcast, col, count, lit, sum, when}
val events = spark.range(0L, 200000L, 1L, 8)
  .select(when(col("id") % 10 < 8, lit(0L)).otherwise(col("id") % 1000).as("key"),
          (col("id") % 137).as("points"))
val players = spark.range(1000).select(col("id").as("key"), (col("id") % 7).as("segment"))
def summarize(dim: org.apache.spark.sql.DataFrame) =
  events.join(dim, Seq("key")).groupBy("segment")
    .agg(sum("points").as("points"), count(lit(1)).as("events")).orderBy("segment")

val baseline = summarize(players.hint("merge"))
val candidate = summarize(broadcast(players))
baseline.explain("formatted")
candidate.explain("formatted")
require(baseline.collect().toSeq == candidate.collect().toSeq, "Join results differ")
// Review the executed plans and shuffle metrics in Spark UI after the actions.
