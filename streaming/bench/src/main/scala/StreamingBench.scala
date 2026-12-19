import com.fasterxml.jackson.databind.{JsonNode, ObjectMapper}
import com.fasterxml.jackson.databind.node.ObjectNode
import org.apache.kafka.clients.admin.{Admin, NewTopic, OffsetSpec}
import org.apache.kafka.clients.consumer.KafkaConsumer
import org.apache.kafka.clients.producer.{KafkaProducer, ProducerRecord}
import org.apache.kafka.common.TopicPartition
import org.apache.kafka.common.serialization.{StringDeserializer, StringSerializer}
import org.apache.spark.sql.SparkSession
import org.apache.spark.sql.streaming.{StreamingQueryProgress, Trigger}

import java.nio.file.{Files, Path, Paths}
import java.time.{Duration, Instant}
import java.util.{Collections, Properties, UUID}
import java.util.concurrent.TimeUnit.SECONDS
import scala.jdk.CollectionConverters._
import scala.util.Using

object StreamingBench {
  private val Broker = "127.0.0.1:19092"
  private val Partitions = 3
  private val Json = new ObjectMapper
  private val Wait = Duration.ofSeconds(20)

  private case class Send(partition: Int, offset: Long, thenMs: Double, ackMs: Double, ackLatency: Double)
  private case class Batch(progress: StreamingQueryProgress, remaining: Long, sends: Seq[Send]) {
    val startMs: Double = Instant.parse(progress.timestamp).toEpochMilli.toDouble
    val triggerMs: Long = progress.durationMs.get("triggerExecution")
    val processingMs: Long = progress.durationMs.get("addBatch")
  }

  def main(args: Array[String]): Unit = {
    val events = sys.env.getOrElse("EVENTS", "600").toInt
    val cap = sys.env.getOrElse("CAP", "120").toInt
    require(cap >= Partitions && cap < events && events <= 5000, "Choose 3 <= CAP < EVENTS <= 5000")
    val reportPath = Paths.get(sys.env("REPORT_PATH")).toAbsolutePath
    require(!Files.exists(reportPath), "Choose a fresh REPORT_PATH")

    val workspace = Files.createTempDirectory("studio-streaming-")
    try {
      Using.resource(Admin.create(properties())) { admin =>
        // A nondefault name, fresh topic names and a fixed loopback broker prevent reuse of live data.
        admin.describeCluster().clusterId().get(20, SECONDS)
        val spark = SparkSession.builder()
          .appName("Studio streaming benchmark")
          .master("local[2]")
          .config("spark.driver.host", "127.0.0.1")
          .config("spark.driver.bindAddress", "127.0.0.1")
          .config("spark.sql.shuffle.partitions", "3")
          .config("spark.sql.warehouse.dir", workspace.resolve("warehouse").toUri.toString)
          .getOrCreate()
        spark.sparkContext.setLogLevel("WARN")
        try {
          val report = Json.createObjectNode()
          report.put("source", "measured")
          report.put("partitions", Partitions)
          report.put("cap", cap)
          if (sys.env.get("STUDIO_ABBA").contains("1")) {
            val trials = report.putArray("trials")
            val order = Seq("baseline", "optimized", "baseline", "optimized", "optimized", "baseline")
            order.zipWithIndex.foreach { case (route, index) =>
              val result = runCase(admin, spark, workspace, events, cap, s"$route-$index",
                id => if (route == "baseline") 0 else id % Partitions)
              result.put("route", route)
              if (index >= 2) trials.add(result)
            }
            report.put("warmups", 2)
          } else {
            val cases = Json.createObjectNode()
            cases.set[JsonNode]("baseline", runCase(admin, spark, workspace, events, cap, "baseline", _ => 0))
            cases.set[JsonNode]("optimized", runCase(admin, spark, workspace, events, cap, "optimized", _ % Partitions))
            report.set[JsonNode]("cases", cases)
          }
          report.put("captured_at", Instant.now().toString)
          Files.createDirectories(reportPath.getParent)
          Json.writerWithDefaultPrettyPrinter().writeValue(reportPath.toFile, report)
          println(s"Verified both Spark streaming runs. Evidence written to ${reportPath.getFileName}")
        } finally spark.stop()
      }
    } finally {
      Using.resource(Files.walk(workspace)) { paths =>
        paths.sorted(java.util.Comparator.reverseOrder[Path]()).forEach(path => Files.delete(path))
      }
    }
  }

  private def properties(entries: (String, String)*): Properties = {
    val props = new Properties
    props.setProperty("bootstrap.servers", Broker)
    entries.foreach { case (key, value) => props.setProperty(key, value) }
    props
  }

  private def runCase(
      admin: Admin, spark: SparkSession, workspace: Path, events: Int, cap: Int,
      name: String, route: Int => Int
  ): ObjectNode = {
    val topic = s"studio-streaming-$name-${UUID.randomUUID()}"
    admin.createTopics(Collections.singleton(new NewTopic(topic, Partitions, 1.toShort))).all().get(20, SECONDS)
    val caseRoot = Files.createDirectory(workspace.resolve(name))
    val sink = caseRoot.resolve("parquet")
    val checkpoint = caseRoot.resolve("checkpoint")
    val clockNanos = System.nanoTime()
    val clockEpoch = System.currentTimeMillis()
    def wallMs = clockEpoch + (System.nanoTime() - clockNanos) / 1000000.0
    val producerConfig = properties("acks" -> "all", "linger.ms" -> "5", "max.block.ms" -> "20000")
    def publish(first: Int, end: Int): Seq[Send] =
      Using.resource(new KafkaProducer(producerConfig, new StringSerializer, new StringSerializer)) { producer =>
        val pending = (first until end).map { id =>
          val sent = wallMs
          val record = new ProducerRecord[String, String](topic, Integer.valueOf(route(id)), id.toString, id.toString)
          val acknowledged = new java.util.concurrent.CompletableFuture[Send]()
          producer.send(record, (metadata, error) => {
            if (error != null) acknowledged.completeExceptionally(error)
            else {
              val ack = wallMs
              acknowledged.complete(Send(metadata.partition(), metadata.offset(), sent, ack, ack - sent))
            }
            ()
          })
          acknowledged
        }
        pending.map(_.get(20, SECONDS))
      }

    val firstSends = publish(0, cap)
    val (firstProgress, _) = drain(spark, topic, checkpoint, sink, cap)
    val firstIds = readIds(spark, sink)
    require(firstIds.sorted == (0 until cap).toList, s"$name failed initial data reconciliation")

    val allSends = firstSends ++ publish(cap, events)
    val totals = endOffsets(admin, topic)
    val peakLag = totals.sum - firstIds.size
    require(totals.sum == events && peakLag == events - cap, "Kafka end offsets disagree with fixture size")

    val (restartProgress, restartSeconds) = drain(spark, topic, checkpoint, sink, cap)
    require(firstProgress.head.id == restartProgress.head.id &&
      firstProgress.head.runId != restartProgress.head.runId, "Spark restart did not reuse the checkpoint")

    val finalIds = readIds(spark, sink)
    val duplicates = finalIds.size - finalIds.distinct.size
    val missing = (0 until events).count(id => !finalIds.contains(id))
    require(finalIds.sorted == (0 until events).toList, s"$name failed post-restart data reconciliation")
    val (groupBefore, groupAfter) = observeGroup(admin, topic, totals)
    val batches = batchesFor(firstProgress, cap, topic, allSends) ++
      batchesFor(restartProgress, events, topic, allSends)
    require(batches.map(_.sends.length).sum == events, "Kafka offsets do not reconcile with Spark progress")
    require(batches.forall(_.sends.length <= cap), "A batch exceeded the offset budget")
    require(batches.last.remaining == 0, "Spark checkpoint did not drain the backlog")

    val result = Json.createObjectNode()
    result.put("events", events)
    val counts = result.putArray("partition_counts")
    totals.foreach(count => counts.add(count))
    result.put("group_lag_before", groupBefore)
    result.put("group_lag_after", groupAfter)
    result.put("peak_stream_lag", peakLag)
    result.put("final_stream_lag", batches.last.remaining)
    result.put("throughput_eps", (events - cap) / restartSeconds)
    result.put("restart_seconds", restartSeconds)
    // A successful report captures delivery discrepancies. Transport or Spark failures abort the benchmark.
    result.put("error_rate", (missing + duplicates).toDouble / events)
    val stages = result.putObject("stages_ms")
    stages.set[JsonNode]("produce_ack", percentile(allSends.map(_.ackLatency)))
    stages.set[JsonNode]("kafka_to_batch", percentile(batches.flatMap(b =>
      b.sends.map(s => math.max(0.0, b.startMs - s.ackMs)))))
    stages.set[JsonNode]("batch_processing", percentile(batches.map(_.processingMs.toDouble)))
    stages.set[JsonNode]("end_to_end", percentile(batches.flatMap(b =>
      b.sends.map(s => math.max(0.0, b.startMs + b.triggerMs - s.thenMs)))))
    val recovery = result.putObject("recovery")
    recovery.put("first_committed", firstIds.size)
    recovery.put("after_restart_committed", finalIds.size)
    recovery.put("duplicates", duplicates)
    recovery.put("missing", missing)
    val progressRows = result.putArray("batches")
    batches.foreach { batch =>
      val row = progressRows.addObject()
      row.put("id", batch.progress.batchId)
      row.put("rows", batch.progress.numInputRows)
      row.put("remaining", batch.remaining)
      row.put("trigger_ms", batch.triggerMs)
    }
    println(s"$name case: partition counts $totals, recovered ${finalIds.size} unique records")
    result
  }

  private def drain(
      spark: SparkSession, topic: String, checkpoint: Path, sink: Path, cap: Int
  ): (Seq[StreamingQueryProgress], Double) = {
    val stream = spark.readStream.format("kafka")
      .option("kafka.bootstrap.servers", Broker)
      .option("subscribe", topic)
      .option("startingOffsets", "earliest")
      .option("maxOffsetsPerTrigger", cap.toString)
      .load()
      .selectExpr("CAST(value AS STRING) AS id", "partition", "offset")
    val started = System.nanoTime()
    val query = stream.writeStream
      .format("parquet")
      .outputMode("append")
      .option("checkpointLocation", checkpoint.toString)
      .option("path", sink.toString)
      .trigger(Trigger.AvailableNow())
      .start()
    try {
      require(query.awaitTermination(90000), "Spark drain did not terminate in 90 seconds")
      val elapsed = (System.nanoTime() - started) / 1e9
      val progress = query.recentProgress.toList.filter(_.numInputRows > 0)
      require(progress.nonEmpty, "Spark did not record any committed data batches")
      progress -> elapsed
    } finally if (query.isActive) query.stop()
  }

  private def readIds(spark: SparkSession, path: Path): List[Int] =
    spark.read.parquet(path.toString).select("id").collect().toList.map(row => row.getString(0).toInt)

  private def endOffsets(admin: Admin, topic: String): Seq[Long] = {
    val keys = (0 until Partitions).map(index => new TopicPartition(topic, index))
    val end = admin.listOffsets(keys.map(_ -> OffsetSpec.latest()).toMap.asJava).all().get(20, SECONDS)
    keys.map(key => end.get(key).offset())
  }

  private def observeGroup(admin: Admin, topic: String, totals: Seq[Long]): (Long, Long) = {
    val group = s"$topic-audit"
    val config = properties("group.id" -> group, "enable.auto.commit" -> "false", "auto.offset.reset" -> "earliest")
    val offsets = (0 until Partitions).map(i => new TopicPartition(topic, i))
    def lag: Long = {
      val commits = admin.listConsumerGroupOffsets(group).partitionsToOffsetAndMetadata().get(20, SECONDS)
      offsets.zip(totals).map { case (partition, end) =>
        end - Option(commits.get(partition)).map(_.offset()).getOrElse(0L)
      }.sum
    }
    Using.resource(new KafkaConsumer(config, new StringDeserializer, new StringDeserializer)) { consumer =>
      consumer.subscribe(Collections.singleton(topic))
      val deadline = System.nanoTime() + Wait.toNanos
      val seen = scala.collection.mutable.Set.empty[Int]
      while (consumer.assignment().size() != Partitions && System.nanoTime() < deadline) {
        consumer.poll(Duration.ofMillis(100)).iterator().asScala.foreach(r => seen.add(r.value().toInt))
      }
      require(consumer.assignment().size() == Partitions, "Kafka subscription did not assign all three partitions")
      val lagBefore = lag
      while (seen.size < totals.sum && System.nanoTime() < deadline) {
        consumer.poll(Duration.ofMillis(100)).iterator().asScala.foreach(r => seen.add(r.value().toInt))
      }
      require(seen.toList.sorted == (0 until totals.sum.toInt).toList, "Kafka consumer group saw unexpected IDs")
      consumer.commitSync(Wait)
      val lagAfter = lag
      require(lagBefore == totals.sum && lagAfter == 0, "Kafka group offsets did not reconcile")
      lagBefore -> lagAfter
    }
  }

  private def batchesFor(
      progress: Seq[StreamingQueryProgress], end: Int, topic: String, sends: Seq[Send]
  ): Seq[Batch] = progress.map { batch =>
    val source = batch.sources.head
    def offsets(json: String): Seq[Long] = {
      val values = if (json == null) Json.createObjectNode() else Json.readTree(json).path(topic)
      (0 until Partitions).map(i => values.path(i.toString).asLong(0))
    }
    val from = offsets(source.startOffset)
    val to = offsets(source.endOffset)
    val matched = sends.filter(s => s.offset >= from(s.partition) && s.offset < to(s.partition))
    require(matched.size == batch.numInputRows, "Spark progress has unreconciled batch offsets")
    Batch(batch, end - to.sum, matched)
  }

  private def percentile(samples: Seq[Double]): ObjectNode = {
    require(samples.nonEmpty, "Cannot calculate percentiles without samples")
    val sorted = samples.sorted
    val result = Json.createObjectNode()
    for (rank <- Seq(50, 95, 99)) {
      result.put(s"p$rank", sorted(math.ceil(sorted.size * (rank / 100.0)).toInt - 1))
    }
    result.put("samples", sorted.size)
    result
  }
}
