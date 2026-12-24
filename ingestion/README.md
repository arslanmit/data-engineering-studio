# Fault-tolerant ingestion

Copy a paged HTTP feed into a database, kill the worker at any moment, and still count every event exactly once. The service, the workers and the database run in one disposable container of the [reproducible workspace](../workspace_runner/README.md). All data is synthetic.

## Run it

You need Docker and Python 3.12. From the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'from web.script_runner import IMAGE; print(IMAGE)' | xargs docker pull
.venv/bin/python -m ingestion.acceptance
```

The last command starts 96 containers, prints ten checks and exits with status 1 if one of them fails. It takes about a minute. Add `--output <file>` to keep the evidence.

To choose faults and designs yourself, build the site, start the [local runner](../lakehouse/runner/README.md) and open `/ingestion.html`. The [public page](https://arslanmit.github.io/data-engineering-studio/ingestion.html) replays the same choices from recorded runs.

The page creates the project `rewards-ingestion`. Edit its files in `.workspaces/projects/rewards-ingestion/source/`, for example `increment.sql`, and run it again on the page or with `.venv/bin/python -m workspace_runner run rewards-ingestion`. The project keeps its own copy of the program. Delete its folder to start again with the current one.

## What happens in a run

| Step | Where |
| --- | --- |
| The service answers with pages of two deliveries. It can refuse the first request with HTTP 429 and send one page twice. | [`project/service.py`](project/service.py) |
| The worker reads the saved cursor, asks for the next page and waits when the service refuses, fails or drops the connection. | [`project/worker.py`](project/worker.py) |
| One transaction keeps the page as it came and merges it. Every statement reads only this page, its events and its players. | [`project/increment.sql`](project/increment.sql) |
| The worker saves the cursor behind the page: after the data, in the same transaction, or before the data. | `save()` in `worker.py` |
| The supervisor kills the worker between its two writes, looks at a copy of the database, and starts a successor. A last sync finds nothing new. | [`project/main.py`](project/main.py) |
| The host compares the published result with a full pass over the feed in DuckDB. | [`reconcile.py`](reconcile.py) |

`increment.sql` runs in SQLite inside the container, in DuckDB on the host and in DuckDB in the browser. The file is the same in all three places. Warehouses usually write the third statement as `MERGE`.

## Which design keeps every event

| Save the cursor | A crash between the two writes | Use it when |
| --- | --- | --- |
| After the data | The page is read and merged again. The event ID makes the repeat harmless. | The data and the cursor live in different systems |
| In one transaction with the data | Neither write happened, so the page is read again. | One database holds both |
| Before the data | The page is lost. Later syncs report no error. | Never |

The event ID is needed in every design, because the producer itself sends event A twice. Player and points cannot replace it: events A and B are two awards with the same values.

An event ID that arrives with two different payloads is a conflict. All its versions move to `quarantine`, and an award that an earlier page added is withdrawn.

## What the guarantee needs

- The feed grows only at its end, and a cursor keeps its meaning. An event that appears behind a saved cursor is never read. If a source can do that, read its last pages again on every sync. The event ID makes this harmless.
- An event keeps its ID, and a retry changes only `ingested_at`.
- Another sync follows. One sync gives up after six failed tries for a page, if the service keeps leading it back to the same place, or if it is asked to wait more than 30 seconds. Nothing is lost, because the next sync continues at the saved cursor.
- The answer that ends a sync is current. If the service says "no more" from an old cache, the rest waits for the next sync.
- A delivery that breaks the contract stops the sync before its page is saved. Everything behind it waits until somebody acts.
- The guarantee covers the tables. A message sent for each new award would need its own protection against repeats.

## What a run publishes

| Dataset | Content |
| --- | --- |
| `awards`, `quarantine`, `player_totals` | The result. Its digest is the same for every run that is correct |
| `raw_pages` | Each saved page byte for byte, with the cursor that asked for it |
| `saved_cursor` | Where the next sync continues |
| `timeline` | What each process did, with measured times. Its rows make the snapshot's own digest differ between runs |

## How the check judges

The worker's own log only tells the story on the page. The checks use other witnesses:

- The service logs each request with its own clock, and each page with its SHA-256. It marks a page that it cut off.
- Python's HTTP client announces every answer that a worker really receives, so a refusal cannot exist only in the log of the service.
- The supervisor sees how a worker ended, and reads what it left in the database with queries of its own. It gives SQLite almost no memory, so SQLite writes into its file before the commit. A kill then often leaves a half-written file, which the next worker must repair.
- SQLite announces every statement before it runs, and counts the rows of every commit.
- The host computes the expected result from the feed and repeats the increments from the kept pages.

A wait that the service asks for must last that long by the service's own clock. The other pauses are random. On average, they must last at least 20 milliseconds. A slow computer only makes them longer, so it cannot turn a correct program into a broken one. It could hide a missing pause if a worker needed that long just to come back.

All of them except the host share the worker's container, so they catch mistakes and not a malicious program. `tests/test_ingestion_checks.py` breaks the program in 64 ways and requires the matching check to notice. It also replaces the worker's log, once by silence and once by inventions, and changes the program in harmless ways. Every check must still pass then.

## Change it

The page shows its evidence beside this source, so a test and the site build reject evidence of other code. The checks compare whole rows, so a new column in a published table needs its place in `reconcile.py` as well. They also expect every transaction to start with `BEGIN IMMEDIATE`, which keeps two workers from merging at the same time. After a change here or in `workspace_runner/`, record the evidence again:

```sh
.venv/bin/python -m ingestion.acceptance --output docs/evidence/ingestion.json
```

| Tests | Cover |
| --- | --- |
| `tests/test_ingestion_worker.py` | HTTP answers, page contract, old pages, two workers at once, table scans, and the merge in both engines |
| `tests/test_ingestion_checks.py` | The acceptance checks against broken programs, without Docker |
| `tests/test_ingestion_lab.py` | The exercise, its API and the recorded evidence |
| `tests/test_ingestion_story.mjs` | Every sentence that the page can say |
| `tests/ingestion_smoke.py` | The local page in Chromium. Build the browser bundle first |

## Scope

- Every run starts with an empty database in the memory of its container. Within a run the database outlives each worker, so the checks cover killed processes. They do not cover a lost container or a power failure, and a later run does not continue from an earlier snapshot.
- A snapshot publishes data and cursor together, so the gap between the two exists only inside a run.
- The service is synthetic and runs on the loopback address of the container. Nothing connects to a real source.
- The database is SQLite, because the pinned Python image contains it. Other databases commit in the same order but have not been tested.
