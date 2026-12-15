# Ultimate Incident verification

| Field | Value |
| --- | --- |
| Date | December 15, 2026, 21:21–21:22 UTC |
| Implementation commit | `112917fdcd9e07c095721fbef56cf8cd732b8b20` |
| Expected sales digest | `fc2508ab79bcd4bb6d1f99cb64e3fc72724cf60e0fdb28ec3cef45a1928b23e8` |
| Environment | Apple Silicon macOS, CPython 3.12.0, DuckDB 2.0.1, Chromium 156.0.8078.4 |

## Integrated run

The capacity model schedules 1,680 simulated deliveries over 12 seconds with processing paused during second 4. Seven delivery offsets carry synthetic payloads, including five sales and two malformed packets. Only payloads actually processed by the partition model enter validation. Each synthetic sales stream then exercises an interrupted acknowledgement and SQLite replay. The resulting sales records must match the expected count and digest before DuckDB can calculate the KPI. Publication additionally requires the capacity and cost target, packet accounting, and a verified replay.

The passing configuration used two consumers, balanced partition routing, quarantine, and the durable checkpoint. The modeled queue peaked at 540 and drained by second 10 at a cost of 24 of 36 simulated units. All seven tracked payloads arrived. Two rejected payloads were preserved with their original content and reasons: offset 250 was malformed JSON and offset 1100 had a nonnumeric amount. `sale-103` replayed once. Five unique sales reconciled to 2,095 USD cents.

| Scenario | Observed decision |
| --- | --- |
| Two balanced consumers, quarantine, durable checkpoint | All four gates passed, $20.95 |
| One skewed consumer | Only four traced payloads processed, `sale-103` and `sale-104` missing, revenue withheld |
| Discard the two malformed packets | Sales digest matched, packet accounting failed, revenue withheld |
| Restore after unverified offset 4 | `sale-104` missing, durable replay and revenue checks failed, revenue withheld |
| Four balanced consumers | Queue drained by second 7, cost 48 exceeded 36, revenue withheld |
| Full rewind with quarantine and two balanced consumers | Three duplicates replayed, same five sales and $20.95 |

Reproduce with `python -m pipeline.incident --workers 2 --routing balanced --policy quarantine --restore committed`. All 37 tests passed from a clean clone. The transport test checked every delivery offset, including ordering relative to arrival, no delivery during the pause, no duplicate offset, and agreement between counted work and traced deliveries.

## Browser and HTTP

Chromium verified four blocking choices and the successful release at 320, 390, 768, and 1366 CSS pixels in English and Turkish. The run tested the keyboard, traced offsets, retained quarantine payloads, and API interruption. Interruption cleared stale results. Four invalid requests returned HTTP 400. Missing Revenue still returned $16.96 in the browser. There were zero external browser requests and zero uncaught page errors.

The workload and faults are synthetic. The local run verifies the combined scenario and the underlying local code. Live distributed recovery, capacity measurements, hosted CI, and alternate mission solution modes require separate verification.
