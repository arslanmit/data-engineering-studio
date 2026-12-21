package studio

import java.nio.file.Files
import scala.concurrent.{Await, ExecutionContext}
import scala.concurrent.duration.*
import scala.util.Random
import org.scalacheck.Gen
import org.scalatest.funsuite.AnyFunSuite
import org.scalatestplus.scalacheck.ScalaCheckPropertyChecks

class RewardReleaseSuite extends AnyFunSuite with ScalaCheckPropertyChecks:
  test("a retry is ignored and separate equal-value events both contribute") {
    val expected = RewardSummary(Map("player-a" -> 16L, "player-b" -> 9L))
    assert(RewardRelease.summarize(RewardRelease.fixture) == Right(expected))
    assert(expected.json == """{"players":2,"points":25}""")
  }

  test("negative, missing, nonnumeric and conflicting input are rejected") {
    assert(RewardRelease.parse("event,p,-1") == Left(RewardIssue.InvalidPoints("event", "-1")))
    assert(RewardRelease.parse("event,,7") == Left(RewardIssue.MalformedRow("event,,7")))
    assert(RewardRelease.parse("event,p,abc") == Left(RewardIssue.InvalidPoints("event", "abc")))
    assert(RewardRelease.summarize(Vector("event,p,7", "event,p,8")) ==
      Left(RewardIssue.ConflictingEvent("event")))
  }

  test("the asynchronous release writes a valid artifact and leaves it alone on validation failure") {
    given ExecutionContext = ExecutionContext.global
    val path = Files.createTempFile("studio-rewards-", ".json")
    try
      val good = Await.result(RewardRelease.build(RewardRelease.fixture, path), 5.seconds)
      assert(good.exists(_.points == 25))
      assert(Files.readString(path).trim == """{"players":2,"points":25}""")
      val bad = Await.result(RewardRelease.build(Vector("event,p,0"), path), 5.seconds)
      assert(bad == Left(RewardIssue.InvalidPoints("event", "0")))
      assert(Files.readString(path).trim == """{"players":2,"points":25}""")
    finally Files.deleteIfExists(path)
  }

  test("valid events preserve reward totals after random reordering and retries") {
    val rewards = Gen.listOf(Gen.zip(Gen.choose(1, 12), Gen.choose(1, 500000)))
    forAll(rewards, minSuccessful(100)) { pairs =>
      val original = pairs.zipWithIndex.map { case ((player, points), index) =>
        s"reward-$index,player-$player,$points"
      }
      val retried = new Random(42).shuffle(original ++ original)
      val expected = RewardSummary(
        pairs.groupMap(_._1)(_._2.toLong).view.mapValues(_.sum).map { (player, points) =>
          s"player-$player" -> points
        }.toMap
      )
      assert(RewardRelease.summarize(retried) == Right(expected))
    }
  }

  test("totals wider than Int remain correct") {
    val expected = RewardSummary(Map("p" -> (Int.MaxValue.toLong * 2L)))
    assert(RewardRelease.summarize(Vector(s"e1,p,${Int.MaxValue}", s"e2,p,${Int.MaxValue}")) ==
      Right(expected))
  }
