# Corrupted Packets verification

| Field | Value |
| --- | --- |
| Date | December 15, 2026, 20:37–20:38 UTC |
| Implementation commit | `02d4a38b7c4b9858b15511a45365bc87e0e66a11` |
| JSONL fixture SHA-256 | `ba374ba49a550db889d4fea7cbacf441b0709451f9d511e7a2792fd6c228e5d3` |
| Environment | Apple Silicon macOS, CPython 3.12.0, Chromium 156.0.8078.4 |

## Reproduce

```sh
python -m unittest discover -s tests -v
python -m pipeline.packets --output-dir packet-output
```

The 16-test suite passed from a clean clone. The command wrote `accepted.jsonl` and `quarantine.jsonl` to the new directory. An independent readback matched the two files to the printed report and confirmed the rejected payloads matched their input lines. A second run targeting the same directory failed without overwriting the first run.

| Source line | Decision |
| --- | --- |
| 1 | Accepted, `evt-101` |
| 2 | Quarantine, missing field |
| 3 | Quarantine, unsupported schema |
| 4 | Accepted, `evt-104` |
| 5 | Quarantine, invalid level type |
| 6 | Quarantine, malformed JSON |
| 7 | Quarantine, duplicate field name |

Received 7, accepted 2, quarantined 5. All seven source lines were accounted for. Unit cases also covered incorrect JSON object types, nonstandard constants, unexpected fields, Boolean values, and level and identifier boundaries.

## Browser and HTTP

Chromium verified the mission route, incorrect and correct selections, keyboard interaction, the per-row reason list, and the executed Python source at 320, 390, 768, and 1366 CSS pixels. Both English and Turkish rendered without horizontal overflow. An interrupted request cleared the previous result and displayed an error. Four invalid selection queries returned HTTP 400.

Traffic Storm still cleared lag at simulated second 9 with two balanced consumers. Purchase Replay still yielded $9.98. No external browser requests or uncaught page errors occurred.

This evidence covers synthetic files, a local Python validator, and loopback browser execution. Distributed schema validation and live quarantine persistence remain pending.
