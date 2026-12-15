# Missing Revenue verification

| Field | Value |
| --- | --- |
| Date | December 15, 2026, 21:04–21:05 UTC |
| Implementation commit | `9bc780f8d8a8c7b9259b652b9a18745dd947eaa5` |
| Manifest SHA-256 | `cf23152153c83f603f60623e53c7021cb34f281c51298fb8330ceac431edc566` |
| Environment | Apple Silicon macOS, CPython 3.12.0, DuckDB 2.0.1, Chromium 156.0.8078.4 |

## Reconciliation outcomes

The synthetic manifest covers four hours. The initial target has one sale at 10:00 UTC and one at 12:00 UTC. The manifest expects two sales at 11:00 UTC and confirms that 13:00 UTC has zero sales.

| Run | 11:00 UTC result | Restored rows | Verified outcome |
| --- | --- | ---: | --- |
| Audit with available archive | Exact archive found | 0 | Revenue withheld |
| Backfill with available archive | Exact source records recovered | 2 | Four sales, $16.96 |
| Backfill without archive | Source missing | 0 | Revenue withheld |
| Backfill with altered file | Digest mismatch | 0 | Revenue withheld |

The matching original and altered candidates each contained two rows totaling 598 cents. The original canonical digest was `c492dc457fa81534fe8e4867a44f7eab0c5021c742c0bd7644c9de29390f6a96`. The altered digest was `19a62c269a08fcd0ec145d7238a1b0a2b4bc06373a95b59e72164ce189e079b6`. Only the original records `rev-101` and `rev-102` entered the working target.

All 30 tests passed in a clean clone with `python -m unittest discover -s tests -v`. The tests check idempotency, missing versus verified-empty coverage, malformed fields, partial target preservation, and event ID uniqueness. Reproduce the scenarios using `python -m pipeline.revenue --archive available`, `--archive available --recover`, `--archive unavailable --recover`, and `--archive mismatch --recover`.

## Browser and HTTP

Chromium checks at 320, 390, 768, and 1366 CSS pixels compared the audit and all three restore outcomes. They verified the manifest and archive digests, displayed SQL only after successful reconciliation, and exercised keyboard submission and English/Turkish switching. An interrupted request cleared stale results. Four malformed HTTP query cases returned 400. The Frozen Pipeline browser regression still returned $20.95. There were zero uncaught page errors and zero external requests.

The mission uses a local in-memory working target and synthetic source files. Live backfill, operational persistence, and remote CI need separate verification.
