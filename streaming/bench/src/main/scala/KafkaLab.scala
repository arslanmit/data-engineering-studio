import com.fasterxml.jackson.databind.{JsonNode, ObjectMapper}
import com.fasterxml.jackson.databind.node.ObjectNode
import org.apache.kafka.clients.admin.{Admin, NewTopic, OffsetSpec}
import org.apache.kafka.clients.consumer.{ConsumerRecord, KafkaConsumer, RangeAssignor}
import org.apache.kafka.clients.producer.{KafkaProducer, ProducerRecord}
import org.apache.kafka.common.{ConsumerGroupState, TopicPartition}
import org.apache.kafka.common.serialization.{StringDeserializer, StringSerializer}

import java.nio.file.{Files, Paths}
import java.time.Duration
import java.util.{Collections, Properties, UUID}
import java.util.concurrent.TimeUnit.SECONDS
import scala.collection.mutable.ArrayBuffer
import scala.jdk.CollectionConverters._
import scala.util.Using

object KafkaLab {
  private val Broker = "127.0.0.1:19092"
  private val Partitions = 3
  private val Wait = Duration.ofSeconds(20)
  private val Poll = Duration.ofMillis(100)
  private val Json = new ObjectMapper

  private def properties(values: (String, String)*): Properties = {
    val result = new Properties
    result.setProperty("bootstrap.servers", Broker)
    values.foreach { case (key, value) => result.setProperty(key, value) }
    result
  }

  def main(args: Array[String]): Unit = {
    val path = Paths.get(sys.env("KAFKA_REPORT")).toAbsolutePath
    require(!Files.exists(path), "Choose a fresh KAFKA_REPORT path")
    val run = s"studio-resilience-${UUID.randomUUID()}"
    val topic = s"$run-group"
    val idTopic = s"$run-idempotence"
    val schemaTopic = s"$run-schema"
    val dlqTopic = s"$run-dlq"
    val replication = sys.env.getOrElse("KAFKA_REPLICATION_FACTOR", "3").toShort
    require(Set[Short](1, 3)(replication), "Expected one or three replica copies")
    val result = Json.createObjectNode()
    Using.resource(Admin.create(properties())) { admin =>
      val topics = Seq(topic, idTopic, schemaTopic, dlqTopic).map(name => new NewTopic(name, Partitions, replication))
      admin.createTopics(topics.asJava).all().get(20, SECONDS)
      Using.resource(new KafkaProducer(producerConfig, new StringSerializer, new StringSerializer)) { producer =>
        result.set[JsonNode]("rebalance", rebalance(admin, producer, topic))
        result.set[JsonNode]("idempotence", idempotence(admin, idTopic))
        result.set[JsonNode]("schema", schemas(producer, schemaTopic, dlqTopic))
      }
    }
    Json.writerWithDefaultPrettyPrinter().writeValue(path.toFile, result)
  }

  private def producerConfig: Properties =
    properties("acks" -> "all", "enable.idempotence" -> "true", "retries" -> Int.MaxValue.toString,
      "max.in.flight.requests.per.connection" -> "5", "max.block.ms" -> "20000")

  private def consumer(group: String, member: String): KafkaConsumer[String, String] =
    new KafkaConsumer(properties("group.id" -> group, "client.id" -> member,
      "enable.auto.commit" -> "false", "auto.offset.reset" -> "earliest",
      "partition.assignment.strategy" -> classOf[RangeAssignor].getName), new StringDeserializer, new StringDeserializer)

  private def send(producer: KafkaProducer[String, String], topic: String, partition: Int, key: String, value: String) =
    producer.send(new ProducerRecord[String, String](topic, Integer.valueOf(partition), key, value)).get(20, SECONDS)

  private def poll(members: Seq[KafkaConsumer[String, String]]): Seq[ConsumerRecord[String, String]] =
    members.flatMap(_.poll(Poll).iterator().asScala.toVector)

  private def awaitCondition(label: String, seconds: Long)(attempt: => Boolean): Unit = {
    val deadline = System.nanoTime() + SECONDS.toNanos(seconds)
    var ready = false
    while (!ready && System.nanoTime() < deadline) ready = attempt
    require(ready, s"Timed out waiting for $label")
  }

  private def rebalance(admin: Admin, producer: KafkaProducer[String, String], topic: String): ObjectNode = {
    val group = s"$topic-audit"
    val seen = ArrayBuffer.empty[Int]
    val memberCounts = ArrayBuffer.empty[Int]
    val partitionCounts = ArrayBuffer.empty[Seq[Int]]

    def stage(members: Seq[KafkaConsumer[String, String]], phase: Int): Unit = {
      awaitCondition(s"${members.size} members with three assigned partitions", 45) {
        seen ++= poll(members).map(_.value().toInt)
        val assignments = members.map(_.assignment().asScala.toSet)
        assignments.forall(_.nonEmpty) && assignments.flatten.size == Partitions &&
          assignments.flatten.toSet.size == Partitions
      }
      val groupState = admin.describeConsumerGroups(Collections.singleton(group)).all().get(20, SECONDS).get(group)
      require(groupState.state() == ConsumerGroupState.STABLE && groupState.members().size() == members.size,
        "Broker reported an unexpected group assignment")
      val counts = groupState.members().asScala.toVector.map(_.assignment().topicPartitions().size()).sorted
      require(counts == (if (members.size == 2) Vector(1, 2) else Vector(3)), "Invalid partition distribution")
      memberCounts += groupState.members().size()
      partitionCounts += counts

      val first = phase * 6
      for (id <- first until first + 6) send(producer, topic, id % Partitions, id.toString, id.toString)
      awaitCondition(s"six records in group phase $phase", 45) {
        seen ++= poll(members).map(_.value().toInt)
        seen.size >= first + 6
      }
      members.foreach(_.commitSync(Wait))
      require(seen.sorted.toVector == (0 until first + 6).toVector, "Group replay or missing records in phase")
    }

    Using.resource(consumer(group, "initial")) { first =>
      first.subscribe(Collections.singleton(topic))
      stage(Seq(first), 0)
      Using.resource(consumer(group, "joining")) { joined =>
        joined.subscribe(Collections.singleton(topic))
        stage(Seq(first, joined), 1)
      }
      stage(Seq(first), 2)
    }

    val partitions = (0 until Partitions).map(number => new TopicPartition(topic, number))
    val logs = admin.listOffsets(partitions.map(_ -> OffsetSpec.latest()).toMap.asJava).all().get(20, SECONDS)
    val committed = admin.listConsumerGroupOffsets(group).partitionsToOffsetAndMetadata().get(20, SECONDS)
    val lag = partitions.map(partition => logs.get(partition).offset() - committed.get(partition).offset()).sum
    val missing = (0 until 18).count(id => !seen.contains(id))
    val duplicates = seen.size - seen.distinct.size
    require(lag == 0 && missing == 0 && duplicates == 0, "Group offset reconciliation failed")
    val result = Json.createObjectNode()
    val members = result.putArray("member_counts")
    memberCounts.foreach(members.add(_))
    val split = result.putArray("partition_counts")
    partitionCounts.foreach { counts =>
      val row = split.addArray()
      counts.foreach(row.add(_))
    }
    result.put("events", seen.size)
    result.put("group_lag_after", lag)
    result.put("missing", missing)
    result.put("duplicates", duplicates)
    result
  }

  private def read(topic: String, count: Int): Seq[ConsumerRecord[String, String]] = {
    val parts = (0 until Partitions).map(number => new TopicPartition(topic, number))
    Using.resource(consumer(s"$topic-reader", "sample-reader")) { subscriber =>
      val rows = ArrayBuffer.empty[ConsumerRecord[String, String]]
      subscriber.assign(parts.asJava)
      subscriber.seekToBeginning(parts.asJava)
      awaitCondition(s"$count records on $topic", 30) {
        rows ++= poll(Seq(subscriber))
        rows.size >= count
      }
      require(rows.size == count, s"Unexpected record count on $topic")
      rows.toVector
    }
  }

  private def idempotence(admin: Admin, topic: String): ObjectNode =
    Using.resource(new KafkaProducer(producerConfig, new StringSerializer, new StringSerializer)) { producer =>
      val ids = Seq("payment-a", "payment-b", "payment-b", "payment-c")
      val writes = ids.map(id => send(producer, topic, 0, id, id))
      require(writes.map(_.offset()) == (0L until 4L), "Unexpected producer offsets")
      val partition = new TopicPartition(topic, 0)
      val states = admin.describeProducers(Collections.singleton(partition))
        .partitionResult(partition).get(20, SECONDS).activeProducers().asScala.toVector
      require(states.size == 1 && states.head.producerId() >= 0 && states.head.lastSequence() == 3,
        "Broker did not track the idempotent producer sequence")
      val readIds = read(topic, ids.size).map(_.value())
      require(readIds == ids, "Unexpected logical IDs in idempotence experiment")
      val retries = producer.metrics().asScala.collectFirst {
        case (key, metric) if key.group() == "producer-metrics" && key.name() == "record-retry-total" =>
          metric.metricValue().asInstanceOf[Number].longValue()
      }
      require(retries.nonEmpty, "Producer retry metric unavailable")
      val result = Json.createObjectNode()
      result.put("enabled", true)
      result.put("acks", "all")
      result.put("retry_limit", Int.MaxValue)
      result.put("physical_records", readIds.size)
      result.put("unique_event_ids", readIds.distinct.size)
      result.put("application_duplicates", readIds.size - readIds.distinct.size)
      result.put("broker_last_sequence", states.head.lastSequence())
      result.put("retries_observed", retries.get)
      result
    }

  private def decode(payload: JsonNode): Either[String, (Int, String)] = {
    val version = payload.path("version")
    val id = payload.path("event_id")
    val amount = payload.path("amount_cents")
    val currency = payload.path("currency")
    if (!version.isIntegralNumber || !version.canConvertToInt || !Set(1, 2)(version.intValue()))
      Left("unsupported_version")
    else if (!id.isTextual || id.textValue().isBlank) Left("invalid_id")
    else if (!amount.isIntegralNumber || !amount.canConvertToLong || amount.longValue() < 0) Left("invalid_amount")
    else if (version.intValue() == 1) Right(1 -> "USD")
    else if (currency.isMissingNode) Right(2 -> "USD")
    else if (!currency.isTextual || !currency.textValue().matches("[A-Z]{3}")) Left("invalid_currency")
    else Right(2 -> currency.textValue())
  }

  private def schemas(producer: KafkaProducer[String, String], source: String, target: String): ObjectNode = {
    val input = Seq(
      """{"version":1,"event_id":"old","amount_cents":50}""",
      """{"version":2,"event_id":"new","amount_cents":90,"currency":"EUR"}""",
      """{"version":3,"event_id":"unsupported","amount_cents":20}""",
      """{"version":2,"event_id":"invalid","amount_cents":"not-a-number"}"""
    )
    input.zipWithIndex.foreach { case (row, index) => send(producer, source, 0, index.toString, row) }
    val accepted = ArrayBuffer.empty[(Int, String)]
    val rejected = ArrayBuffer.empty[String]
    read(source, input.size).foreach { record =>
      val decoded = try decode(Json.readTree(record.value())) catch {
        case _: com.fasterxml.jackson.core.JsonProcessingException => Left("malformed_json")
      }
      decoded match {
        case Right(value) => accepted += value
        case Left(reason) =>
          val envelope = Json.createObjectNode()
          envelope.put("reason", reason)
          envelope.put("source_topic", source)
          envelope.put("source_partition", record.partition())
          envelope.put("source_offset", record.offset())
          envelope.put("original_payload", record.value())
          val encoded = Json.writeValueAsString(envelope)
          send(producer, target, 0, record.key(), encoded)
          rejected += encoded
      }
    }
    val dlq = read(target, 2).map(_.value())
    val reasons = dlq.map(raw => Json.readTree(raw).path("reason").textValue())
    require(accepted.toVector == Vector(1 -> "USD", 2 -> "EUR"), "Version normalization did not match")
    require(reasons == Seq("unsupported_version", "invalid_amount") && dlq == rejected.toVector,
      "DLQ evidence differs from rejected source records")
    val result = Json.createObjectNode()
    result.put("accepted_v1", accepted.count(_._1 == 1))
    result.put("accepted_v2", accepted.count(_._1 == 2))
    result.put("v1_default_currency", accepted.head._2)
    result.put("v2_currency", accepted.last._2)
    result.put("dlq_records", dlq.size)
    val reasonList = result.putArray("dlq_reasons")
    reasons.foreach(reasonList.add(_))
    result
  }
}
