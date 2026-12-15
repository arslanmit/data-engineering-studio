# Frozen Pipeline verification

| Field | Value |
| --- | --- |
| Date | December 15, 2026, 20:59–21:00 UTC |
| Implementation commit | `375cbff1485567cc6c058add84106acb1357a0e1` |
| Synthetic stream SHA-256 | `c5683e4f82f64af91baade57ee8b150a26e39e60150ca85220a724ec3e357295` |
| Environment | Apple Silicon macOS, CPython 3.12.0, SQLite 3.42.0, Chromium 156.0.8078.4 |

The stream hash is computed on the UTF-8 output of `json.dumps(STREAM, separators=(",", ":"))`.

## Interruption and recovery

Each trial commits offset 3 in the local SQLite ledger, raises an interruption before advancing the checkpoint, closes the connection, and reopens the existing database from disk. Rows 1–3 are already durable and the stored checkpoint is 2 at reopen. The receipt table and the sales write share a transaction. The checkpoint advances over contiguous committed offsets.

| Restart choice | Replayed IDs | Coverage | Final checkpoint | Verified revenue |
| --- | --- | --- | ---: | ---: |
| After durable offset 2 | `sale-103` | 5 / 5 | 5 | $20.95 |
| From the beginning | `sale-101`, `sale-102`, `sale-103` | 5 / 5 | 5 | $20.95 |
| After unverified offset 4 | None | 4 / 5, missing `sale-104` | 3 | Blocked |

All 21 tests passed in a clean clone using `python -m unittest discover -s tests -v`. An independent reopen queried five receipts, five unique sales, and 2,095 USD cents after successful replay. A conflicting amount or an offset mapped to a different event ID left the original ledger and receipt unchanged. The CLI reproduces each comparison with `python -m pipeline.recovery --restore committed`, `--restore beginning`, or `--restore optimistic`.

## Browser and HTTP

At 320, 390, 768, and 1366 CSS pixels, Chromium verified English and Turkish rendering, the three restart options, missing and replayed ID display, keyboard submission, and the executed checkpoint code. An initial 320-pixel overflow from the long English headline was fixed and the checks passed on retest. Four malformed HTTP choices returned 400. An interrupted API request cleared old results. Purchase Replay returned $9.98, Traffic Storm cleared at simulated second 9, and Corrupted Packets accepted two rows. The browser recorded zero uncaught page errors and zero external requests.

This is a controlled local SQLite interruption between commit and acknowledgement. Distributed service recovery and remote CI require separate verification.
