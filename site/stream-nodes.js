// Source excerpts are copied from the repository paths identified in each step.
// The simulator shows names and evidence in each language. The other words belong to the technical diagrams, which are in English.
export const streaming = [
  {
    "id": "scala",
    "title": "Scala",
    "summary": "Follow a synthetic JSON line through parsing, typed validation and the two possible decision branches.",
    "proof": "scala/README.md",
    "steps": [
      {
        "name": {"en": "Read JSONL", "de": "JSONL lesen", "tr": "JSONL’yi oku"},
        "edge": "",
        "detail": "The Scala command reads UTF-8 input and attaches a one-based source line number before calling the validator.",
        "code": "      case \"packets\" :: input :: output :: Nil =>\n        val decisions = PacketContract.json.createArrayNode()\n        for (line, index) <- Files.readAllLines(Path.of(input), UTF_8).asScala.zipWithIndex do\n          decisions.add(PacketContract.classify(index + 1, line))\n        Files.writeString(Path.of(output), decisions.toPrettyString + \"\\n\", UTF_8)",
        "file": "scala/src/main/scala/studio/StudioLab.scala",
        "evidence": {"en": "The parity check compares the complete ordered Scala and Python decision arrays for the seven-line fixture.", "de": "Der Paritätstest vergleicht alle Entscheidungen von Scala und Python für die sieben Beispielzeilen, vollständig und in der richtigen Reihenfolge.", "tr": "Eşleşme kontrolü, yedi satırlık örnek için Scala ve Python kararlarını eksiksiz ve sırasıyla karşılaştırır."},
        "failure": "A malformed record appears between two good records.",
        "action": "Retain its source line number so you can locate and correct it without losing the surrounding records."
      },
      {
        "name": {"en": "Parse the envelope", "de": "Den Umschlag parsen", "tr": "Zarfı ayrıştır"},
        "edge": "Raw line and index",
        "detail": "Jackson parses a single JSON value. The decoder forwards objects to validation and returns a typed rejection for malformed input or unexpected JSON shapes.",
        "code": "  def decode(raw: String): Either[Rejection, Event] =\n    try\n      Option(json.readTree(raw)).filterNot(_.isMissingNode) match\n        case Some(packet: ObjectNode) => validate(packet)\n        case Some(_)                  => Left(Rejection.NotObject)\n        case None                     => Left(Rejection.InvalidJson)\n    catch\n      case error: JsonProcessingException if error.getOriginalMessage.startsWith(\"Duplicate field \") =>\n        Left(Rejection.DuplicateKey)\n      case _: JsonProcessingException => Left(Rejection.InvalidJson)",
        "file": "scala/src/main/scala/studio/PacketContract.scala",
        "evidence": {"en": "Packet contract tests exercise malformed JSON, trailing values and duplicate keys.", "de": "Die Tests des Paketvertrags prüfen kaputtes JSON, überzählige Werte am Ende und doppelte Schlüssel.", "tr": "Paket sözleşmesinin testleri bozuk JSON’u, sonda kalan değerleri ve tekrar eden anahtarları dener."},
        "failure": "A producer sends the same key twice in one object.",
        "action": "Enforce duplicate-key checking and quarantine the original line with its rejection code."
      },
      {
        "name": {"en": "Enforce the contract", "de": "Den Vertrag durchsetzen", "tr": "Sözleşmeyi uygula"},
        "edge": "JSON object",
        "detail": "The validator checks the supported schema before constructing a typed Event with a validated ID, enumerated event type and bounded integer level.",
        "code": "      val id = packet.get(\"event_id\").textValue\n      val eventType = packet.get(\"event_type\").textValue\n      val level = packet.get(\"level\")\n      for\n        eventId <- Option(id).filter(eventIdPattern.matches).toRight(Rejection.InvalidEventId)\n        kind <- EventType.values.find(_.wireName == eventType).toRight(Rejection.InvalidEventType)\n        value <- Option.when(intInRange(level, 1, 999))(level.intValue).toRight(Rejection.InvalidLevel)\n      yield Event(eventId, kind, value)",
        "file": "scala/src/main/scala/studio/PacketContract.scala",
        "evidence": {"en": "Packet contract tests accept level 999 and reject Boolean, fractional and out-of-range levels.", "de": "Laut den Tests des Paketvertrags wird Level 999 angenommen. Boolesche Werte, Kommazahlen und Level außerhalb des Bereichs werden abgelehnt.", "tr": "Paket sözleşmesinin testleri seviye 999’u kabul eder. Doğru/yanlış türündeki (boolean), küsuratlı ve aralık dışı seviyeleri reddeder."},
        "failure": "A producer starts sending a decimal level field.",
        "action": "Reject the field and update the producer. Any contract expansion should have its own compatibility checks."
      },
      {
        "name": {"en": "Record the decision", "de": "Die Entscheidung festhalten", "tr": "Kararı kaydet"},
        "edge": "Typed event or rejection",
        "detail": "An accepted decision contains normalized event fields. A quarantined decision carries the rejection code and original text.",
        "code": "    decode(raw) match\n      case Right(event) =>\n        result.put(\"status\", \"accepted\").putObject(\"event\")\n          .put(\"event_id\", event.eventId)\n          .put(\"schema_version\", 1)\n          .put(\"event_type\", event.eventType.wireName)\n          .put(\"level\", event.level)\n      case Left(reason) =>\n        result.put(\"status\", \"quarantined\").put(\"reason\", reason.code).put(\"raw\", raw)\n    result",
        "file": "scala/src/main/scala/studio/PacketContract.scala",
        "evidence": {"en": "The seven-line fixture reconciles to two accepted and five quarantined decisions.", "de": "Die sieben Beispielzeilen ergeben zwei angenommene Pakete und fünf in Quarantäne.", "tr": "Yedi satırlık örnekten iki kabul ve beş karantina kararı çıkar."},
        "failure": "Quarantine volume rises after a client release.",
        "action": "Group rejections by reason, check the new client payload contract and replay corrected records."
      }
    ]
  },
  {
    "id": "kafka",
    "title": "Kafka",
    "summary": "Trace a controlled consumer-group change across three partitions in the isolated resilience lab.",
    "proof": "docs/evidence/RESILIENCE-LAB.md",
    "steps": [
      {
        "name": {"en": "Change membership", "de": "Die Mitglieder ändern", "tr": "Üyeliği değiştir"},
        "edge": "",
        "detail": "A second consumer subscribes to the same topic, participates in one phase and closes. The first consumer stays active across all phases.",
        "code": "    Using.resource(consumer(group, \"initial\")) { first =>\n      first.subscribe(Collections.singleton(topic))\n      stage(Seq(first), 0)\n      Using.resource(consumer(group, \"joining\")) { joined =>\n        joined.subscribe(Collections.singleton(topic))\n        stage(Seq(first, joined), 1)\n      }\n      stage(Seq(first), 2)\n    }",
        "file": "streaming/bench/src/main/scala/KafkaLab.scala",
        "evidence": {"en": "The broker reported stable membership at 1, 2 and 1 consumers across the three phases.", "de": "Der Broker meldete in den drei Phasen eine stabile Gruppe mit 1, 2 und 1 Consumern.", "tr": "Broker, üç aşamada sırayla 1, 2 ve 1 tüketicili kararlı bir grup bildirdi."},
        "failure": "A member joins while the group is busy.",
        "action": "Wait for a stable assignment before measuring partition ownership and consumption."
      },
      {
        "name": {"en": "Verify ownership", "de": "Die Zuteilung prüfen", "tr": "Sahipliği doğrula"},
        "edge": "Subscription and poll",
        "detail": "The coordinator assigns three partitions. The lab checks that every partition has one owner and that the broker reports the intended membership.",
        "code": "      val groupState = admin.describeConsumerGroups(Collections.singleton(group)).all().get(20, SECONDS).get(group)\n      require(groupState.state() == ConsumerGroupState.STABLE && groupState.members().size() == members.size,\n        \"Broker reported an unexpected group assignment\")\n      val counts = groupState.members().asScala.toVector.map(_.assignment().topicPartitions().size()).sorted\n      require(counts == (if (members.size == 2) Vector(1, 2) else Vector(3)), \"Invalid partition distribution\")\n      memberCounts += groupState.members().size()\n      partitionCounts += counts",
        "file": "streaming/bench/src/main/scala/KafkaLab.scala",
        "evidence": {"en": "The stable assignments were three partitions, then a one-plus-two split, then three again.", "de": "In der stabilen Gruppe hatte zuerst ein Consumer alle drei Partitionen. Dann hatte einer eine und der andere zwei, danach hatte wieder einer alle drei.", "tr": "Kararlı paylaşımda üç bölüm önce tek tüketicideydi. Sonra bir tüketici bir, öbürü iki bölüm aldı. En sonda üçü yeniden tek tüketiciye geçti."},
        "failure": "A consumer takes longer than expected between polls.",
        "action": "Check rebalance activity and processing time before tuning poll budgets or changing group size."
      },
      {
        "name": {"en": "Route the records", "de": "Die Datensätze verteilen", "tr": "Kayıtları dağıt"},
        "edge": "Stable assignments",
        "detail": "The producer writes six synthetic IDs per phase, using the ID modulo the partition count for explicit routing.",
        "code": "      val first = phase * 6\n      for (id <- first until first + 6) send(producer, topic, id % Partitions, id.toString, id.toString)\n      awaitCondition(s\"six records in group phase $phase\", 45) {\n        seen ++= poll(members).map(_.value().toInt)\n        seen.size >= first + 6\n      }",
        "file": "streaming/bench/src/main/scala/KafkaLab.scala",
        "evidence": {"en": "The group processed 18 IDs across the three phases.", "de": "Die Gruppe verarbeitete in den drei Phasen zusammen 18 IDs.", "tr": "Grup üç aşamada toplam 18 kimlik işledi."},
        "failure": "One key concentrates work on a single partition.",
        "action": "Compare lag and input distribution by partition. Evaluate changes to the routing key against ordering requirements."
      },
      {
        "name": {"en": "Commit processed offsets", "de": "Verarbeitete Offsets committen", "tr": "İşlenen offset’leri commit et"},
        "edge": "Polled event IDs",
        "detail": "Consumers commit offsets synchronously after the poll loop has received the planned records. The test also checks the entire ID sequence.",
        "code": "      awaitCondition(s\"six records in group phase $phase\", 45) {\n        seen ++= poll(members).map(_.value().toInt)\n        seen.size >= first + 6\n      }\n      members.foreach(_.commitSync(Wait))\n      require(seen.sorted.toVector == (0 until first + 6).toVector, \"Group replay or missing records in phase\")",
        "file": "streaming/bench/src/main/scala/KafkaLab.scala",
        "evidence": {"en": "The measured run reported zero missing IDs and zero duplicate IDs.", "de": "Im gemessenen Lauf fehlte keine ID, und keine war doppelt.", "tr": "Ölçülen koşuda eksik ya da tekrar eden kimlik çıkmadı."},
        "failure": "A worker stops after a side effect and before its offset commit.",
        "action": "Use an idempotent sink so replay from the last committed offset can repeat safely."
      },
      {
        "name": {"en": "Reconcile lag", "de": "Den Rückstand abgleichen", "tr": "Gecikmeyi doğrula"},
        "edge": "Committed offsets",
        "detail": "The lab subtracts each partition’s committed group offset from its log end and explicitly checks duplicates and missing IDs.",
        "code": "    val partitions = (0 until Partitions).map(number => new TopicPartition(topic, number))\n    val logs = admin.listOffsets(partitions.map(_ -> OffsetSpec.latest()).toMap.asJava).all().get(20, SECONDS)\n    val committed = admin.listConsumerGroupOffsets(group).partitionsToOffsetAndMetadata().get(20, SECONDS)\n    val lag = partitions.map(partition => logs.get(partition).offset() - committed.get(partition).offset()).sum\n    val missing = (0 until 18).count(id => !seen.contains(id))\n    val duplicates = seen.size - seen.distinct.size\n    require(lag == 0 && missing == 0 && duplicates == 0, \"Group offset reconciliation failed\")",
        "file": "streaming/bench/src/main/scala/KafkaLab.scala",
        "evidence": {"en": "The group finished with zero residual lag and matched all 18 expected IDs.", "de": "Am Ende hatte die Gruppe keinen Rückstand (Lag) mehr, und alle 18 erwarteten IDs stimmten.", "tr": "Grup, geride hiç gecikme bırakmadan bitirdi ve beklenen 18 kimliğin hepsi tuttu."},
        "failure": "Lag reaches zero but the downstream record count is short.",
        "action": "Compare expected and written IDs at the sink, then investigate where offsets advanced before processing completed."
      }
    ]
  },
  {
    "id": "spark",
    "title": "Spark",
    "summary": "Follow a bounded Kafka drain, checkpoint reuse and Parquet reconciliation from the isolated streaming benchmark.",
    "proof": "docs/evidence/STREAMING-LAB.md",
    "steps": [
      {
        "name": {"en": "Read bounded offsets", "de": "Begrenzte Offsets lesen", "tr": "Sınırlı sayıda offset oku"},
        "edge": "",
        "detail": "Structured Streaming subscribes to a Kafka topic and keeps partition and offset metadata. The benchmark fixes a 120-offset budget per trigger.",
        "code": "    val stream = spark.readStream.format(\"kafka\")\n      .option(\"kafka.bootstrap.servers\", Broker)\n      .option(\"subscribe\", topic)\n      .option(\"startingOffsets\", \"earliest\")\n      .option(\"maxOffsetsPerTrigger\", cap.toString)\n      .load()\n      .selectExpr(\"CAST(value AS STRING) AS id\", \"partition\", \"offset\")",
        "file": "streaming/bench/src/main/scala/StreamingBench.scala",
        "evidence": {"en": "Both recorded routes used five nonempty batches for 600 synthetic IDs each.", "de": "Beide aufgezeichneten Verteilungen brauchten für ihre 600 synthetischen IDs je fünf Batches, die nicht leer waren.", "tr": "Kaydedilen iki dağıtım da kendi 600 uydurma kimliğini beş dolu partide işledi."},
        "failure": "Spark cannot keep up with incoming traffic.",
        "action": "Compare lag by partition and trigger duration before changing the offset budget or allocating more compute."
      },
      {
        "name": {"en": "Write and checkpoint", "de": "Schreiben, dann Checkpoint", "tr": "Yaz ve kontrol noktası koy"},
        "edge": "Event ID, partition and offset",
        "detail": "Spark appends to Parquet and stores query progress separately. AvailableNow drains available input in bounded triggers and stops.",
        "code": "    val query = stream.writeStream\n      .format(\"parquet\")\n      .outputMode(\"append\")\n      .option(\"checkpointLocation\", checkpoint.toString)\n      .option(\"path\", sink.toString)\n      .trigger(Trigger.AvailableNow())\n      .start()",
        "file": "streaming/bench/src/main/scala/StreamingBench.scala",
        "evidence": {"en": "The first drain checkpointed 120 IDs before 480 more accumulated.", "de": "Beim ersten Leeren kamen 120 IDs in den Checkpoint, danach sammelten sich weitere 480 an.", "tr": "İlk boşaltma 120 kimliği işleyip kontrol noktasını ilerletti, ardından 480 kimlik daha birikti."},
        "failure": "The sink path becomes unavailable.",
        "action": "Resolve the sink issue and verify available storage before resuming with the existing checkpoint."
      },
      {
        "name": {"en": "Resume the query", "de": "Die Abfrage fortsetzen", "tr": "Sorguyu sürdür"},
        "edge": "Checkpoint and pending offsets",
        "detail": "The second drain reuses the checkpoint and output paths. The query identifier survives and the individual execution receives a new run identifier.",
        "code": "    val allSends = firstSends ++ publish(cap, events)\n    val totals = endOffsets(admin, topic)\n    val peakLag = totals.sum - firstIds.size\n    require(totals.sum == events && peakLag == events - cap, \"Kafka end offsets disagree with fixture size\")\n\n    val (restartProgress, restartSeconds) = drain(spark, topic, checkpoint, sink, cap)\n    require(firstProgress.head.id == restartProgress.head.id &&\n      firstProgress.head.runId != restartProgress.head.runId, \"Spark restart did not reuse the checkpoint\")",
        "file": "streaming/bench/src/main/scala/StreamingBench.scala",
        "evidence": {"en": "Both benchmark routes resumed with the same query ID and drained 480 pending events to zero.", "de": "In beiden gemessenen Verteilungen lief die Abfrage mit derselben ID weiter und arbeitete die 480 wartenden Events vollständig ab.", "tr": "Ölçülen iki dağıtım da aynı sorgu kimliğiyle devam etti ve bekleyen 480 olayı sıfıra indirdi."},
        "failure": "An operator points the restarted query at a new checkpoint directory.",
        "action": "Confirm checkpoint identity and sink contents before any restart. Plan an explicit backfill if the original progress is unavailable."
      },
      {
        "name": {"en": "Verify the sink", "de": "Das Ziel prüfen", "tr": "Hedefi doğrula"},
        "edge": "Parquet rows and query progress",
        "detail": "The benchmark reads the output IDs and checks the entire expected sequence so both missing and duplicate records fail validation.",
        "code": "    val finalIds = readIds(spark, sink)\n    val duplicates = finalIds.size - finalIds.distinct.size\n    val missing = (0 until events).count(id => !finalIds.contains(id))\n    require(finalIds.sorted == (0 until events).toList, s\"$name failed post-restart data reconciliation\")",
        "file": "streaming/bench/src/main/scala/StreamingBench.scala",
        "evidence": {"en": "All 600 expected IDs appeared exactly once in both recorded routes.", "de": "Alle 600 erwarteten IDs kamen in beiden aufgezeichneten Verteilungen genau einmal an.", "tr": "Beklenen 600 kimliğin hepsi, kaydedilen iki dağıtımda da tam bir kez göründü."},
        "failure": "The row total matches but one ID occurs twice.",
        "action": "Compare IDs against the expected range and count duplicates before publishing aggregate results."
      }
    ]
  }
];
