# Ümit Arslan Data Engineering Studio

An independent portfolio for exploring how fictional game events become product decisions.

**Data Odyssey / Purchase Replay** asks which of three deliveries count as sales. Select the records, check the result, and inspect the SQL that turns $14.97 in raw deliveries into $9.98 in verified revenue.

**Data Odyssey / Traffic Storm** asks whether consumer capacity or partition routing is blocking recovery. Compare the lag per partition and the fictional resource budget for the same traffic trace.

**Data Odyssey / Corrupted Packets** asks which of seven synthetic deliveries should reach analytics. Inspect each JSONL row, run the local Python validator, and compare accepted and quarantined records.

## Run locally

Prerequisite: Python 3.12.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m web.server
```

Open [the local Studio](http://127.0.0.1:18765). Use `--port 18766` if the default port is occupied. Use the mission navigation to open Traffic Storm or Corrupted Packets. Switch between English and Turkish with the language button. The server listens on loopback and recalculates the fixed, synthetic fixture in a temporary Parquet file on each run.

## Reproduce the calculation

```sh
.venv/bin/python -m pipeline.purchases
.venv/bin/python -m unittest discover -s tests -v
```

Use `--output-dir demo-output` to keep the Parquet file for inspection. Choose a new directory for each run. The fixture and full report use USD cents.

Replay the Traffic Storm simulation without a browser.

```sh
.venv/bin/python -m pipeline.traffic --workers 2 --routing balanced
```

The simulator models one owner per partition and checks that every synthetic arrival is processed or still queued. Cost units are fictional consumer-seconds.

Run the Corrupted Packets validator and retain its two outputs in a new directory.

```sh
.venv/bin/python -m pipeline.packets --output-dir packet-output
```

The command prints one decision per source line. The accepted file contains parsed events. The quarantine file preserves the original rejected payload, source line, and reason.

## Project status

Three playable missions are available locally. The [build plan](docs/BUILD-PLAN.md) covers the rest of the portfolio and the acceptance gates. See the [Purchase Replay evidence](docs/evidence/PURCHASE-REPLAY.md), [Traffic Storm evidence](docs/evidence/TRAFFIC-STORM.md), and [Corrupted Packets evidence](docs/evidence/CORRUPTED-PACKETS.md).
