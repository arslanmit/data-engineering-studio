package studio

class ReplaySuite extends munit.FunSuite:
  private val first = Purchase("A", 499)
  private val second = Purchase("B", 499)
  private val batch = Vector(Delivery(0, first), Delivery(1, second), Delivery(2, first))

  test("a failed acknowledgement preserves the prior offset and accepted sink data") {
    val failed = Replay.batch(Replay.empty, batch)(_.offset != 1)
    assertEquals(failed.issue, Some(ReplayIssue.SinkUnavailable(1)))
    assertEquals(failed.checkpoint, Checkpoint(-1, Map("A" -> 499L)))
  }

  test("replaying after repair advances the offset without counting a purchase twice") {
    val failed = Replay.batch(Replay.empty, batch)(_.offset != 1)
    val retried = Replay.batch(failed.checkpoint, batch)(_ => true)
    assertEquals(retried.issue, None)
    assertEquals(retried.checkpoint, Checkpoint(2, Map("A" -> 499L, "B" -> 499L)))
    assertEquals(retried.checkpoint.revenueCents, 998L)
    assertEquals(Replay.batch(retried.checkpoint, Nil)(_ => true), retried)
  }

  test("a reused transaction ID with a different amount leaves the batch uncommitted") {
    val conflicting = Vector(batch.head, Delivery(1, Purchase("A", 500)))
    val result = Replay.batch(Replay.empty, conflicting)(_ => true)
    assertEquals(result.issue, Some(ReplayIssue.ConflictingPurchase("A")))
    assertEquals(result.checkpoint, Checkpoint(-1, Map("A" -> 499L)))
  }

  test("a discontinuous batch fails before writing to the sink") {
    val result = Replay.batch(Replay.empty, Vector(batch.head, batch.last))(_ => fail("unexpected write"))
    assertEquals(result, ReplayResult(Replay.empty, Some(ReplayIssue.InvalidSequence)))
  }
