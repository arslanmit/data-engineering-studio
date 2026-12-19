import com.fasterxml.jackson.databind.{JsonNode, ObjectMapper}
import com.fasterxml.jackson.databind.node.ObjectNode
import org.apache.spark.sql.SparkSession
import org.apache.spark.sql.functions.{col, window}
import org.apache.spark.sql.streaming.Trigger

import java.lang.management.ManagementFactory
import java.nio.file.{Files, Path, Paths, StandardCopyOption}
import java.time.Instant
import java.util.concurrent.TimeUnit.SECONDS
import scala.jdk.CollectionConverters._
import scala.util.Using

object CrashLab {
  private val Json = new ObjectMapper
  private val WaitSeconds = 90L
  private val InitialCount = 6
  private val TotalCount = 12

  def main(args: Array[String]): Unit = args match {
    case Array("child", root, phase) if Set("before", "after").contains(phase) =>
      child(Paths.get(root), phase)
    case Array() =>
      val output = Paths.get(sys.env("CRASH_REPORT")).toAbsolutePath
      require(!Files.exists(output), "Choose a fresh CRASH_REPORT")
      val scratch = Files.createTempDirectory("studio-crash-lab-")
      try {
        val report = Json.createObjectNode()
        report.put("source", "measured")
        report.set[JsonNode]("crash", crash(Files.createDirectory(scratch.resolve("crash"))))
        val eventTimeRoot = Files.createDirectory(scratch.resolve("watermark"))
        val spark = session(eventTimeRoot)
        try report.set[JsonNode]("watermark", watermark(spark, eventTimeRoot))
        finally spark.stop()
        report.put("captured_at", Instant.now().toString)
        Files.createDirectories(output.getParent)
        Json.writerWithDefaultPrettyPrinter().writeValue(output.toFile, report)
      } finally {
        Using.resource(Files.walk(scratch)) { paths =>
          paths.sorted(java.util.Comparator.reverseOrder[Path]()).forEach(path => Files.delete(path))
        }
      }
    case _ => throw new IllegalArgumentException("Unknown CrashLab invocation")
  }

  private def session(root: Path): SparkSession = {
    val spark = SparkSession.builder()
      .appName("Studio Spark resilience")
      .master("local[2]")
      .config("spark.ui.enabled", "false")
      .config("spark.driver.host", "127.0.0.1")
      .config("spark.driver.bindAddress", "127.0.0.1")
      .config("spark.sql.session.timeZone", "UTC")
      .config("spark.sql.shuffle.partitions", "2")
      .config("spark.sql.warehouse.dir", root.resolve("warehouse").toUri.toString)
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark
  }

  private def writeInput(root: Path, file: String, records: Seq[String]): Unit = {
    val temp = Files.createTempFile(root, "incoming-", ".json")
    Files.writeString(temp, records.mkString("", "\n", "\n"))
    Files.move(temp, root.resolve("input").resolve(file), StandardCopyOption.ATOMIC_MOVE)
  }

  private def writeIds(root: Path, file: String, ids: Range): Unit =
    writeInput(root, file, ids.map(id => s"""{"id":$id}"""))

  private def writeTimes(root: Path, file: String, seconds: Seq[Int]): Unit =
    writeInput(root, file, seconds.map(second => f"""{"event_time":"2026-01-01T00:00:${second}%02dZ"}"""))

  private def spawn(root: Path, phase: String): Process = {
    val java = Paths.get(sys.props("java.home"), "bin", "java").toString
    val opens = ManagementFactory.getRuntimeMXBean.getInputArguments.asScala.filter(_.startsWith("--add-opens="))
    val local = Files.createDirectory(root.resolve(s"$phase-tmp"))
    val command = Seq(java, "-Xmx2g", s"-Djava.io.tmpdir=$local") ++ opens ++ Seq(
      "-cp", sys.props("java.class.path"), "CrashLab", "child", root.toString, phase)
    val child = new ProcessBuilder(command: _*)
      .redirectErrorStream(true)
      .redirectOutput(root.resolve(s"$phase.log").toFile)
    child.environment().put("SPARK_LOCAL_DIRS", local.toString)
    child.start()
  }

  private def awaitMarker(process: Process, marker: Path): JsonNode = {
    val deadline = System.nanoTime() + SECONDS.toNanos(WaitSeconds)
    while (!Files.isRegularFile(marker) && process.isAlive && System.nanoTime() < deadline) {
      Thread.sleep(50)
    }
    require(Files.isRegularFile(marker), s"Spark did not write ${marker.getFileName}")
    Json.readTree(marker.toFile)
  }

  private def withChild[A](root: Path, phase: String)(action: Process => A): A = {
    val process = spawn(root, phase)
    try action(process)
    catch {
      case failure: Exception =>
        Using.resource(Files.lines(root.resolve(s"$phase.log"))) { lines =>
          lines.iterator().asScala.toVector.takeRight(30).foreach(Console.err.println)
        }
        throw failure
    } finally {
      if (process.isAlive) {
        process.destroyForcibly()
        require(process.waitFor(10, SECONDS), s"Spark $phase subprocess did not terminate")
      }
    }
  }

  private def crash(root: Path): ObjectNode = {
    Files.createDirectory(root.resolve("input"))
    writeIds(root, "first.json", 0 until InitialCount)
    val before = withChild(root, "before") { process =>
      val evidence = awaitMarker(process, root.resolve("before.json"))
      require(process.isAlive && Files.isRegularFile(root.resolve("checkpoint/commits/0")),
        "Initial Spark query must be active with its first durable commit")
      process.destroyForcibly()
      require(process.waitFor(10, SECONDS) && process.exitValue() == 137,
        "Spark driver did not terminate with SIGKILL")
      evidence
    }
    writeIds(root, "second.json", InitialCount until TotalCount)
    val resumeStarted = System.nanoTime()
    val after = withChild(root, "after") { process =>
      val evidence = awaitMarker(process, root.resolve("after.json"))
      require(process.waitFor(20, SECONDS) && process.exitValue() == 0, "Spark restart failed")
      evidence
    }
    val recoveryMs = (System.nanoTime() - resumeStarted) / 1000000.0
    val firstIds = before.path("ids").elements().asScala.map(_.asInt()).toVector
    val afterIds = after.path("ids").elements().asScala.map(_.asInt()).toVector
    val duplicates = afterIds.size - afterIds.distinct.size
    val missing = (0 until TotalCount).count(id => !afterIds.contains(id))
    require(firstIds == (0 until InitialCount).toVector, "Initial sink contents did not reconcile")
    require(afterIds == (0 until TotalCount).toVector && duplicates == 0 && missing == 0,
      "Recovered sink contents did not reconcile")
    val sameQueryId = before.path("query_id").asText() == after.path("query_id").asText()
    val changedRunId = before.path("run_id").asText() != after.path("run_id").asText()
    require(sameQueryId && changedRunId, "Restart did not restore the same Spark query")
    val result = Json.createObjectNode()
    result.put("signal", "SIGKILL")
    result.put("exit_code", 137)
    result.put("first_committed", firstIds.size)
    result.put("after_restart_committed", afterIds.size)
    result.put("duplicate_ids", duplicates)
    result.put("missing_ids", missing)
    result.put("same_query_id", sameQueryId)
    result.put("changed_run_id", changedRunId)
    result.put("recovery_ms", recoveryMs)
    result
  }

  private def child(root: Path, phase: String): Unit = {
    val spark = session(root)
    try {
      val trigger = if (phase == "before") Trigger.ProcessingTime("1 second") else Trigger.AvailableNow()
      val sink = root.resolve("parquet").toString
      val query = spark.readStream.schema("id INT").json(root.resolve("input").toString)
        .writeStream
        .format("parquet")
        .option("path", sink)
        .option("checkpointLocation", root.resolve("checkpoint").toString)
        .trigger(trigger)
        .start()
      try {
        if (phase == "before") query.processAllAvailable()
        else require(query.awaitTermination(SECONDS.toMillis(WaitSeconds)), "Restart drain timed out")
        val result = Json.createObjectNode()
        result.put("query_id", query.id.toString)
        result.put("run_id", query.runId.toString)
        val ids = result.putArray("ids")
        spark.read.parquet(sink).select("id").collect().map(_.getInt(0)).sorted.foreach(id => ids.add(id))
        val marker = root.resolve(s"$phase.json")
        val pending = Files.createTempFile(root, "marker-", ".json")
        Json.writeValue(pending.toFile, result)
        Files.move(pending, marker, StandardCopyOption.ATOMIC_MOVE)
        if (phase == "before") query.awaitTermination()
      } finally if (query.isActive) query.stop()
    } finally spark.stop()
  }

  private def watermark(spark: SparkSession, root: Path): ObjectNode = {
    val input = Files.createDirectory(root.resolve("input"))
    val windows = spark.readStream.schema("event_time TIMESTAMP").json(input.toString)
      .withWatermark("event_time", "10 seconds")
      .groupBy(window(col("event_time"), "10 seconds"))
      .count()
    val query = windows.writeStream
      .format("memory")
      .queryName("resilience_windows")
      .outputMode("append")
      .option("checkpointLocation", root.resolve("checkpoint").toString)
      .start()
    def countWindow(start: String): Long = {
      val counts = spark.table("resilience_windows")
        .where(col("window.start") === start).select("count").collect()
      require(counts.length == 1, s"Expected one finalized result for $start")
      counts.head.getLong(0)
    }
    try {
      writeTimes(root, "on-time.json", Seq(1, 25))
      query.processAllAvailable()
      require(countWindow("2026-01-01 00:00:00") == 1L, "Initial event-time window did not finalize")
      writeTimes(root, "late.json", Seq(5, 21))
      query.processAllAvailable()
      val lateProgress = query.recentProgress.filter(_.numInputRows == 2).last
      val observedWatermark = Instant.parse(lateProgress.eventTime.get("watermark"))
      require(observedWatermark == Instant.parse("2026-01-01T00:00:15Z"), "Unexpected watermark before late data")
      val drops = lateProgress.stateOperators.map(_.numRowsDroppedByWatermark).sum
      require(drops == 1L, "Expected Spark to drop exactly one late row")
      writeTimes(root, "advance.json", Seq(50))
      query.processAllAvailable()
      val finalized = countWindow("2026-01-01 00:00:20")
      require(finalized == 2L && countWindow("2026-01-01 00:00:00") == 1L, "Finalized counts do not reconcile")
      val result = Json.createObjectNode()
      result.put("delay_seconds", 10)
      result.put("accepted_late", finalized - 1)
      result.put("dropped_late", drops)
      result.put("rejected_late_count", drops)
      result.put("finalized_event_count", finalized)
      result.put("watermark_before_late", observedWatermark.toString)
      result
    } finally query.stop()
  }
}
