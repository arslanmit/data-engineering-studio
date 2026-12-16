package studio

class PacketContractSuite extends munit.FunSuite:
  private def packet(
      id: String = "\"evt-12\"",
      version: String = "1",
      eventType: String = "\"level_started\"",
      level: String = "4"
  ): String =
    s"""{"event_id":$id,"schema_version":$version,"event_type":$eventType,"level":$level}"""

  test("decode a supported event to its typed representation") {
    assertEquals(PacketContract.decode(packet()), Right(Event("evt-12", EventType.LevelStarted, 4)))
    assertEquals(PacketContract.decode(packet(eventType = "\"level_finished\"", level = "999")),
      Right(Event("evt-12", EventType.LevelFinished, 999)))
  }

  test("reject malformed JSON, trailing values, and duplicate keys") {
    assertEquals(PacketContract.decode(""), Left(Rejection.InvalidJson))
    assertEquals(PacketContract.decode("{"), Left(Rejection.InvalidJson))
    assertEquals(PacketContract.decode(packet() + "[]"), Left(Rejection.InvalidJson))
    assertEquals(PacketContract.decode("""{"nested":{"a":1,"a":2}}"""), Left(Rejection.DuplicateKey))
  }

  test("reject non-object input and missing or unexpected fields") {
    assertEquals(PacketContract.decode("null"), Left(Rejection.NotObject))
    assertEquals(PacketContract.decode("[]"), Left(Rejection.NotObject))
    assertEquals(PacketContract.decode("{}"), Left(Rejection.MissingField))
    assertEquals(PacketContract.decode(packet().dropRight(1) + ""","extra":0}"""), Left(Rejection.UnexpectedField))
  }

  test("enforce schema, ID, type and integer boundaries") {
    for version <- Seq("true", "1.0", "\"1\"", "2") do
      assertEquals(PacketContract.decode(packet(version = version)), Left(Rejection.UnsupportedSchema))
    for id <- Seq("null", "123", "\"evt-12\\n\"", "\"evt-1234567890123\"") do
      assertEquals(PacketContract.decode(packet(id = id)), Left(Rejection.InvalidEventId))
    for kind <- Seq("true", "\"level_paused\"") do
      assertEquals(PacketContract.decode(packet(eventType = kind)), Left(Rejection.InvalidEventType))
    for level <- Seq("false", "1.0", "\"1\"", "0", "1000", "9223372036854775808") do
      assertEquals(PacketContract.decode(packet(level = level)), Left(Rejection.InvalidLevel))
  }
