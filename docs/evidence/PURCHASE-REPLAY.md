# Purchase Replay verification

| Field | Value |
| --- | --- |
| Date | December 15, 2026, 20:19–20:20 UTC |
| Code commit | `99df5bdf81478ad02e28a9d5aa5111609c0d9f78` |
| JSONL fixture SHA-256 | `d3aa922b739a6bdecf7a545a8f80e0f9757245b771f4bdf540334c1b23adf029` |
| Environment | Apple Silicon macOS, Python 3.12.0, DuckDB 2.0.1, Chromium 156.0.8078.4 |

## Clean clone and SQL results

Installed the pinned dependency using the README commands in a clean local clone. All six tests from `python -m unittest discover -s tests -v` passed. They cover equal amounts with distinct transaction IDs, reordering and replay, conflicting values, malformed inputs, and an empty stream.

`python -m pipeline.purchases --output-dir demo-output` produced the following report.

```json
{
  "deliveries": 3,
  "sales": 2,
  "raw_cents": 1497,
  "revenue_cents": 998
}
```

An independent query reopened the Parquet file and read the ordered source rows `[('A', 499), ('B', 499), ('A', 499)]`. The fixture and output both matched the expected records and totals. The clean clone remained clean after the documented commands.

## Browser and HTTP results

| Test | Observed |
| --- | --- |
| English and Turkish at 320, 390, 768, and 1366 CSS pixels | Both languages rendered without horizontal overflow |
| Select three deliveries, including the replay | Retry feedback and $14.97 selected amount |
| Clear the replay via Space, tab to the submit button, press Enter | Correct feedback, two sales and $9.98 verified revenue |
| Select DuckDB SQL in the lineage view | Executed quality check and ranking SQL displayed |
| Interrupt the result request | Error shown and stale totals cleared |
| Repeat a selection index or submit an out-of-range index | HTTP 400 |
| Request an unspecified route | HTTP 404 |
| Page errors and external browser requests | Zero |

This evidence covers the first fixed mission on loopback. Distributed capacity, visitor ingestion, real service roles, and hosted CI remain open.
