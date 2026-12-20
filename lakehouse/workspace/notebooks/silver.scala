// Databricks notebook source
import io.delta.tables.DeltaTable
import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions.{col, expr, trim}
import org.apache.spark.sql.streaming.Trigger

dbutils.widgets.text("schema", "")
dbutils.widgets.text("volume", "")
val schema = dbutils.widgets.get("schema")
val volume = dbutils.widgets.get("volume")
val checkpoint = s"/Volumes/${schema.replace('.', '/')}/$volume/checkpoints/silver"
val bronze = s"$schema.bronze_events"
val silver = s"$schema.silver_events"

spark.conf.set("spark.sql.session.timeZone", "UTC")
spark.sql(s"""
  CREATE TABLE IF NOT EXISTS $silver (
    event_id STRING, player_id STRING, event_time TIMESTAMP, coins BIGINT
  ) USING DELTA
""")

val query = spark.readStream.table(bronze).writeStream
  .option("checkpointLocation", checkpoint)
  .trigger(Trigger.AvailableNow())
  .foreachBatch { (batch: DataFrame, batchId: Long) =>
    val staged = batch.withColumn("parsed_time", expr("try_cast(event_time AS TIMESTAMP)"))
    val valid = col("event_id").isNotNull && trim(col("event_id")) =!= "" &&
      col("player_id").isNotNull && trim(col("player_id")) =!= "" &&
      col("parsed_time").isNotNull && col("coins").isNotNull &&
      col("coins") >= 0 && col("_rescued_data").isNull

    // Keep malformed and rescued rows in Bronze for inspection.
    val events = staged.filter(valid)
      .select(col("event_id"), col("player_id"), col("parsed_time").as("event_time"), col("coins"))
      .distinct()
    require(events.groupBy("event_id").count().filter(col("count") > 1).take(1).isEmpty,
      s"Conflicting payloads for the same key in batch $batchId")
    val conflicts = events.as("incoming").join(spark.table(silver).as("stored"), Seq("event_id"))
      .filter(expr("""NOT (
        incoming.player_id <=> stored.player_id AND
        incoming.event_time <=> stored.event_time AND
        incoming.coins <=> stored.coins
      )"""))
    require(conflicts.take(1).isEmpty, "An existing event ID has a different payload")
    DeltaTable.forName(spark, silver).as("stored")
      .merge(events.as("incoming"), "stored.event_id = incoming.event_id")
      .whenNotMatched().insertAll().execute()
    ()
  }
  .start()
query.awaitTermination()
