package studio

import java.nio.charset.StandardCharsets.UTF_8
import java.nio.file.{Files, Path}
import scala.jdk.CollectionConverters.*

object StudioLab:
  def main(args: Array[String]): Unit =
    args.toList match
      case "packets" :: input :: output :: Nil =>
        val decisions = PacketContract.json.createArrayNode()
        for (line, index) <- Files.readAllLines(Path.of(input), UTF_8).asScala.zipWithIndex do
          decisions.add(PacketContract.classify(index + 1, line))
        Files.writeString(Path.of(output), decisions.toPrettyString + "\n", UTF_8)
      case "replay" :: purchases :: Nil =>
        val batch = Files.readAllLines(Path.of(purchases), UTF_8).asScala.zipWithIndex.map { (line, index) =>
          val data = PacketContract.json.readTree(line)
          Delivery(index.toLong, Purchase(data.get("transaction_id").asText, data.get("cents").asLong))
        }.toVector
        val failed = Replay.batch(Replay.empty, batch)(_.offset != 1)
        val retried = Replay.batch(failed.checkpoint, batch)(_ => true)
        require(failed.issue.contains(ReplayIssue.SinkUnavailable(1)) &&
          failed.checkpoint.lastAcknowledged == -1 && retried.issue.isEmpty)
        println(s"First attempt checkpoint: ${failed.checkpoint.lastAcknowledged}")
        println(s"After replay checkpoint: ${retried.checkpoint.lastAcknowledged}")
        println(s"Unique sales: ${retried.checkpoint.sales.size}")
        println(s"Verified revenue cents: ${retried.checkpoint.revenueCents}")
      case _ =>
        sys.error("Use packets INPUT OUTPUT or replay PURCHASES")
