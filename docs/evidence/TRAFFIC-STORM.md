# Traffic Storm verification

The 12-second synthetic trace consists of six seconds at 240 arrivals and six at 40 arrivals. Four partitions are assigned exclusively to one to four consumers, each with a simulated service limit of 90 events per second. A successful configuration accounts for all arrivals, reports zero lag by recovery second 10, and costs at most 36 consumer-seconds. The drain second is the first zero-lag sample in seconds 7–12.

| Field | Value |
| --- | --- |
| Date | December 15, 2026, 20:32–20:33 UTC |
| Code and trace revision | `7ae5edcf48efe3df606c5484d5c06b1b758c7c33` |
| Environment | Apple Silicon macOS, CPython 3.12.0, DuckDB 2.0.1, Chromium 156.0.8078.4 |

## Reproduce

```sh
python -m unittest discover -s tests -v
python -m pipeline.traffic --workers 2 --routing balanced
python -m pipeline.traffic --workers 1 --routing skewed
```

All 12 tests passed in a clean clone. The simulation tests covered all eight routing and consumer combinations, checked per-second record conservation, and verified worker capacity and exclusive partition ownership. The test suite caught six missing records in an initial version that rounded partition shares independently. Cumulative partition boundaries restored conservation for every time step.

| Routing | Consumers | Peak lag | Final lag | Drain second | Cost | Processed / arrived | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Balanced | 1 | 900 | 600 | Beyond window | 12 | 1,080 / 1,680 | No |
| Balanced | 2 | 360 | 0 | 9 | 24 | 1,680 / 1,680 | Yes |
| Balanced | 3 | 180 | 0 | 9 | 36 | 1,680 / 1,680 | Yes |
| Balanced | 4 | 0 | 0 | 7 | 48 | 1,680 / 1,680 | No |
| Skewed | 1 | 900 | 600 | Beyond window | 12 | 1,080 / 1,680 | No |
| Skewed | 2 | 660 | 318 | Beyond window | 24 | 1,362 / 1,680 | No |
| Skewed | 3 | 660 | 324 | Beyond window | 36 | 1,356 / 1,680 | No |
| Skewed | 4 | 540 | 180 | Beyond window | 48 | 1,500 / 1,680 | No |

In all eight cases, processed records plus final lag equaled 1,680 arrivals. The balanced four-consumer run had zero lag throughout and exceeded the cost budget.

## Browser and HTTP

At 320, 390, 768, and 1366 CSS pixels, Chromium verified both mission links, the default recovery failure, the four-consumer cost failure, the two-consumer success, per-partition inspection, English and Turkish rendering, and keyboard submission. No page errors, horizontal overflow, or external browser requests occurred.

Four malformed simulation requests returned HTTP 400. A simulated connection failure cleared the previous result and showed an error. Navigating back to Purchase Replay and checking rows A and B still returned $9.98.

These are simulated event counts. The run uses a local Python model and records no measured Kafka throughput or hosted capacity.
