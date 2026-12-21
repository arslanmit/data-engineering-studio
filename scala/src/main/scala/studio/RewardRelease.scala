package studio

import java.nio.charset.StandardCharsets.UTF_8
import java.nio.file.{Files, Path}
import scala.concurrent.{Await, ExecutionContext, Future, blocking}
import scala.concurrent.duration.*
import scala.util.Try

final case class RewardEvent(id: String, player: String, points: Int)
final case class RewardSummary(byPlayer: Map[String, Long]):
  def players: Int = byPlayer.size
  def points: Long = byPlayer.values.sum
  def json: String = s"""{"players":$players,"points":$points}"""

enum RewardIssue:
  case MalformedRow(row: String)
  case InvalidPoints(id: String, value: String)
  case ConflictingEvent(id: String)

object RewardRelease:
  val fixture: Vector[String] = Vector(
    "reward-1,player-a,8", "reward-2,player-a,8", "reward-3,player-b,9", "reward-1,player-a,8"
  )

  def parse(row: String): Either[RewardIssue, RewardEvent] =
    row.split(",", -1).map(_.trim) match
      case Array(id, player, value) if id.nonEmpty && player.nonEmpty =>
        Try(value.toInt).toEither
          .left.map(_ => RewardIssue.InvalidPoints(id, value))
          .flatMap { points =>
            Either.cond(points > 0, RewardEvent(id, player, points), RewardIssue.InvalidPoints(id, value))
          }
      case _ => Left(RewardIssue.MalformedRow(row))

  private def remember(events: Map[String, RewardEvent], event: RewardEvent): Either[RewardIssue, Map[String, RewardEvent]] =
    val previous: Option[RewardEvent] = events.get(event.id)
    previous match
      case Some(existing) if existing != event => Left(RewardIssue.ConflictingEvent(event.id))
      case Some(_) => Right(events)
      case None => Right(events.updated(event.id, event))

  def summarize(rows: Iterable[String]): Either[RewardIssue, RewardSummary] =
    val parsed = rows.iterator.foldLeft[Either[RewardIssue, Map[String, RewardEvent]]](Right(Map.empty)) {
      (known, row) =>
        for
          events <- known
          event <- parse(row)
          updated <- remember(events, event)
        yield updated
    }
    parsed.map { events =>
      RewardSummary(events.values.groupMapReduce(_.player)(_.points.toLong)(_ + _))
    }

  def build(
      rows: Vector[String],
      destination: Path
  )(using ExecutionContext): Future[Either[RewardIssue, RewardSummary]] =
    Future(summarize(rows)).map { result =>
      result.foreach(summary => blocking(Files.writeString(destination, summary.json + "\n", UTF_8)))
      result
    }

  def main(args: Array[String]): Unit =
    given ExecutionContext = ExecutionContext.global
    val destination = Path.of(sys.env("STUDIO_REWARD_OUTPUT"))
    Await.result(build(fixture, destination), 15.seconds) match
      case Left(issue) => throw IllegalArgumentException(s"Reward release rejected: $issue")
      case Right(summary) => println(summary.json)
