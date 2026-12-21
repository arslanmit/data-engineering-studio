# Scala engineering lab

The public packet fixture has seven events. The Scala validator decodes each JSON line into an `Either[Rejection, Event]`, labels accepted events, and retains the original text and reason for every quarantined line. The acceptance check compares the full Scala and Python decision arrays, including order, event data and quarantined text.

## Run the checks

From the repository root with JDK 17, sbt and Python 3 available:

```sh
bash scala/check.sh
bash scala/demo.sh packets
bash scala/demo.sh replay
```

The packet demo accepts an optional path to a synthetic JSONL file. Change `schema_version` to `1.0`, `level` to `true`, or repeat a field. Predict the reason before running the validator. A correctly typed level from 1 through 999 passes.

The replay demo models one Kafka partition and an idempotent sink backed by an in-memory map. It injects a failed sink acknowledgement at offset 1 after the first purchase reaches the sink. Predict the checkpoint before retry and whether retransmitting purchase A changes total revenue. The first attempt leaves the committed offset at -1. A successful replay commits offset 2 and counts two sales for 998 USD cents.

## Explain the engineering decision

The parser decides whether an input satisfies the event contract before constructing the typed event. The sink uses the transaction ID as an idempotency key and rejects a repeated ID with a different amount. Source offsets advance only after every write in the batch is acknowledged. A durable implementation needs a sink that stores the idempotency key and its payload across restarts, with offsets tracked separately for each Kafka partition.

- [Packet contract and decision routing](src/main/scala/studio/PacketContract.scala)
- [Checkpoint and replay simulation](src/main/scala/studio/Replay.scala)
- [Data contract tests](src/test/scala/studio/PacketContractSuite.scala)
- [Acknowledgement and replay tests](src/test/scala/studio/ReplaySuite.scala)

## Publish a tested rewards summary

Run this from the repository root with Java 17 and sbt.

```sh
bash scala/release.sh /tmp/studio-rewards.json
cat /tmp/studio-rewards.json
```

The synthetic release fixture contains three distinct rewards worth 25 points across two players. One retry repeats an existing event ID and leaves the totals unchanged. Two equal-point awards with distinct IDs both contribute. A reused ID with changed data blocks the release.

[RewardRelease.scala](src/main/scala/studio/RewardRelease.scala) demonstrates case classes, collection aggregation, `Option` pattern matching, `Try` conversion, `Either` validation and `Future` around the report work. The release script runs the existing test suites and the [ScalaTest and ScalaCheck suite](src/test/scala/studio/RewardReleaseSuite.scala) before replacing the output file. The property test varies player IDs, reward amounts and batch size, then checks that reordering and replay preserve the totals. The fixture and final file are deterministic.

See the [ScalaTest and ScalaCheck integration](https://www.scalatest.org/plus/scalacheck) for the property-checking API.
