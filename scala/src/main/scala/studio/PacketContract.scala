package studio

import com.fasterxml.jackson.core.JsonProcessingException
import com.fasterxml.jackson.databind.{DeserializationFeature, JsonNode, ObjectMapper}
import com.fasterxml.jackson.databind.node.ObjectNode
import scala.jdk.CollectionConverters.*

enum EventType(val wireName: String):
  case LevelStarted extends EventType("level_started")
  case LevelFinished extends EventType("level_finished")

final case class Event(eventId: String, eventType: EventType, level: Int)

enum Rejection(val code: String):
  case InvalidJson extends Rejection("invalid_json")
  case DuplicateKey extends Rejection("duplicate_key")
  case NotObject extends Rejection("not_object")
  case MissingField extends Rejection("missing_field")
  case UnexpectedField extends Rejection("unexpected_field")
  case UnsupportedSchema extends Rejection("unsupported_schema")
  case InvalidEventId extends Rejection("invalid_event_id")
  case InvalidEventType extends Rejection("invalid_event_type")
  case InvalidLevel extends Rejection("invalid_level")

object PacketContract:
  private[studio] val json = new ObjectMapper()
    .enable(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY)
    .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
  private val fields = Set("event_id", "schema_version", "event_type", "level")
  private val eventIdPattern = "evt-[0-9]{1,12}".r

  def decode(raw: String): Either[Rejection, Event] =
    try
      Option(json.readTree(raw)).filterNot(_.isMissingNode) match
        case Some(packet: ObjectNode) => validate(packet)
        case Some(_)                  => Left(Rejection.NotObject)
        case None                     => Left(Rejection.InvalidJson)
    catch
      case error: JsonProcessingException if error.getOriginalMessage.startsWith("Duplicate field ") =>
        Left(Rejection.DuplicateKey)
      case _: JsonProcessingException => Left(Rejection.InvalidJson)

  private def intInRange(node: JsonNode, minimum: Int, maximum: Int): Boolean =
    node.isIntegralNumber && node.canConvertToInt &&
      node.intValue >= minimum && node.intValue <= maximum

  private def validate(packet: ObjectNode): Either[Rejection, Event] =
    val supplied = packet.fieldNames().asScala.toSet
    if !fields.subsetOf(supplied) then Left(Rejection.MissingField)
    else if supplied != fields then Left(Rejection.UnexpectedField)
    else if !intInRange(packet.get("schema_version"), 1, 1) then Left(Rejection.UnsupportedSchema)
    else
      val id = packet.get("event_id").textValue
      val eventType = packet.get("event_type").textValue
      val level = packet.get("level")
      for
        eventId <- Option(id).filter(eventIdPattern.matches).toRight(Rejection.InvalidEventId)
        kind <- EventType.values.find(_.wireName == eventType).toRight(Rejection.InvalidEventType)
        value <- Option.when(intInRange(level, 1, 999))(level.intValue).toRight(Rejection.InvalidLevel)
      yield Event(eventId, kind, value)

  def classify(line: Int, raw: String): ObjectNode =
    val result = json.createObjectNode().put("line", line)
    decode(raw) match
      case Right(event) =>
        result.put("status", "accepted").putObject("event")
          .put("event_id", event.eventId)
          .put("schema_version", 1)
          .put("event_type", event.eventType.wireName)
          .put("level", event.level)
      case Left(reason) =>
        result.put("status", "quarantined").put("reason", reason.code).put("raw", raw)
    result
