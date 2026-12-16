package studio

final case class Purchase(id: String, cents: Long)
final case class Delivery(offset: Long, purchase: Purchase)

enum ReplayIssue:
  case InvalidSequence
  case SinkUnavailable(offset: Long)
  case ConflictingPurchase(id: String)

final case class Checkpoint(lastAcknowledged: Long, sales: Map[String, Long]):
  def revenueCents: Long = sales.values.sum

final case class ReplayResult(checkpoint: Checkpoint, issue: Option[ReplayIssue])

/** Models one partition and a sink that is idempotent by transaction ID. */
object Replay:
  val empty = Checkpoint(-1, Map.empty)

  def batch(initial: Checkpoint, deliveries: Seq[Delivery])(
      publish: Delivery => Boolean
  ): ReplayResult =
    val nextOffset = initial.lastAcknowledged + 1
    if !deliveries.iterator.zipWithIndex.forall((item, index) => item.offset == nextOffset + index) then
      ReplayResult(initial, Some(ReplayIssue.InvalidSequence))
    else
      var sales = initial.sales
      val pending = deliveries.iterator
      while pending.hasNext do
        val delivery = pending.next()
        val Purchase(id, cents) = delivery.purchase
        if sales.get(id).exists(_ != cents) then
          return ReplayResult(initial.copy(sales = sales), Some(ReplayIssue.ConflictingPurchase(id)))
        if !publish(delivery) then
          return ReplayResult(initial.copy(sales = sales), Some(ReplayIssue.SinkUnavailable(delivery.offset)))
        sales = sales.updated(id, cents)
      val lastAcknowledged = deliveries.lastOption.fold(initial.lastAcknowledged)(_.offset)
      ReplayResult(Checkpoint(lastAcknowledged, sales), None)
