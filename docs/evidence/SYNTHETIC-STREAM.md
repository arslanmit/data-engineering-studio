# Local synthetic stream verification

Verification ran on December 15, 2026 at 21:49–21:50 UTC on Apple Silicon macOS with CPython 3.12. The SQLite database was created in a new temporary directory and used only for synthetic events.

## Producer interruption and resume

1. Start `python -m pipeline.synthetic --db "$db" produce --size 6 --interval-ms 500` with no batch limit. Read the first two committed outputs from stdout.
2. Run `python -m pipeline.synthetic --db "$db" consume --size 5` and inspect `status`. Kill the test producer while it awaits its next batch.
3. Start a fresh process with `produce --size 6 --batches 1` using the same file. Run `consume --size 8 --batches 3 --interval-ms 100` and inspect the final status.

| Observation | Measured result |
| --- | --- |
| Continuous producer | Produced sequences 1–6, then 7–12, observed after 0.541 seconds from process launch |
| Before interruption | 12 produced, 5 processed, lag 7, checkpoint 5 |
| Interruption | Producer exited on SIGKILL with code -9 |
| Producer restart | Next committed sequence 13, last sequence 18 |
| Consumer processing after restart | Batch sizes 8, 5, 0 |
| Final status | 18 produced, 18 processed, lag 0, checkpoint 18 |
| Independent SQL | 18 rows, 18 distinct event IDs, six purchases, 2,494 USD cents, one source label |

The run demonstrates timed production without any visitor or network input. Event IDs derive from the persisted stream identity and sequence. The consumer updates its checkpoint and counters in one transaction. Existing records have no automatic expiration.

The 42-test suite checked restart and replay, contention across multiple SQLite connections, source enforcement, batch bounds, and rollback on a missing sequence. The restart assertion was corrected to expect 1,397 cents for the distinct nine-event fixture, corresponding to 499 + 299 + 599 cents.

The producer and consumer run as local foreground processes. Visitor consent and ingestion, hosted scheduling, and the distributed pipeline still require separate implementation and verification.
