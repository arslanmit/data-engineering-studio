# Ümit Arslan Data Engineering Studio

An independent portfolio for exploring how fictional game events become product decisions.

**Data Odyssey / Purchase Replay** asks which of three deliveries count as sales. Select the records, check the result, and inspect the SQL that turns $14.97 in raw deliveries into $9.98 in verified revenue.

## Run locally

Prerequisite: Python 3.12.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m web.server
```

Open [the local Studio](http://127.0.0.1:18765). Use `--port 18766` if the default port is occupied. Switch between English and Turkish with the language button. The server listens on loopback and recalculates the fixed, synthetic fixture in a temporary Parquet file on each run.

## Reproduce the calculation

```sh
.venv/bin/python -m pipeline.purchases
.venv/bin/python -m unittest discover -s tests -v
```

Use `--output-dir demo-output` to keep the Parquet file for inspection. Choose a new directory for each run. The fixture and full report use USD cents.

## Project status

The first playable mission is available locally. The [build plan](docs/BUILD-PLAN.md) covers the rest of the portfolio and the acceptance gates. See [test evidence](docs/evidence/PURCHASE-REPLAY.md) for the tested environments and results.
