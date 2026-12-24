# Warehouse backfill

Turn the pages of the [ingestion stage](../ingestion/README.md) into a small star schema with dbt. Skip some loads, come back for them later, and end with the same rows as a full refresh. dbt and DuckDB run in one disposable container of the [reproducible workspace](../workspace_runner/README.md). All data is synthetic.

## Run it

You need Docker and Python 3.12. From the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'from web.script_runner import IMAGE; print(IMAGE)' | xargs docker pull
docker build --tag studio-dbt:1.11.7 workspace_runner/images/dbt
.venv/bin/python -m warehouse.acceptance
```

The last command starts 23 containers, prints 13 checks and exits with status 1 if one of them fails. It takes about two to three minutes, and up to three containers with 512 MB each run at the same time. Add `--output <file>` to keep the evidence.

To choose surprises and designs yourself, build the site, start the [local runner](../lakehouse/runner/README.md) and open `/warehouse.html`. The [public page](https://arslanmit.github.io/data-engineering-studio/warehouse.html) replays the same choices from recorded runs.

The page creates the project `rewards-warehouse`. Edit its files in `.workspaces/projects/rewards-warehouse/source/`, for example `models/dim_player.sql`, and run it again on the page or with `.venv/bin/python -m workspace_runner run rewards-warehouse`. The project keeps its own copy of the program. Delete its folder to start again with the current one. dbt reads the models and their configuration once in a run, so a configuration cannot depend on `first_load`, `last_load` or `build`.

## What happens in a run

| Build | Loads | What it shows |
| --- | --- | --- |
| 1 | 1 to 4 | The reference workload: three awards and 25 points |
| 2 | 8 | The scheduler has skipped loads 5 to 7 |
| 3 | 4 to 7 | The backfill comes back for the gap, and reads load 4 a second time |
| 4 | 1 to 8 | A full refresh in an empty database |

Load 5 brings an award from the day before. Load 6 delivers award C again, but with 90 points instead of 9. Load 7 brings a move that happened an hour before award A, so A belongs to another team. Four awards and 26 points are correct in the end: 8 for team Elk and 18 for team Owl.

## The tables

```mermaid
flowchart LR
  RP[raw_pages] --> SD[stg_delivery] --> AV[award_variant] --> F[fct_award]
  RM[raw_moves] --> SM[stg_move] --> MV[move_variant] --> P[dim_player]
  AV --> P --> F --> T[team_points]
  P --> T
  AV --> Q[quarantine]
  SD & SM --> N[news] -.-> P & F
  D[dim_date]
```

| Relation | One row for | How a build changes it |
| --- | --- | --- |
| [`stg_delivery`](project/models/stg_delivery.sql), [`stg_move`](project/models/stg_move.sql) | Each delivery and each move of a load | Replaces the rows of its loads |
| [`award_variant`](project/models/award_variant.sql), [`move_variant`](project/models/move_variant.sql) | Each different content of an event or move. Two variants are a contradiction | View |
| [`news`](project/models/news.sql) | Each player about whom the loads of this build say anything | View |
| [`dim_player`](project/models/dim_player.sql) | Each time that a player spent in a team, with `valid_from` and `valid_to` (slowly changing dimension, type 2) | Replaces all versions of the players with news |
| [`fct_award`](project/models/fct_award.sql) | Each award, with the version of the player at that moment and the day | Replaces all awards of the players with news |
| [`dim_date`](project/models/dim_date.sql) | Each day of the calendar | Written again |
| [`team_points`](project/models/team_points.sql) | Each day and team | Written again |
| [`quarantine`](project/models/quarantine.sql) | Each variant of an award that contradicts itself | View |

The start of a version belongs to it and the end does not. An award from the time before the first known move belongs to the team `Unknown`, so no join can lose it. The column `build` holds the number of the build that wrote a row.

## Which design ends where a full refresh ends

An increment has to find every row that its loads can change, and it has to remove as well as add. The project finds the players with news and [replaces everything about them](project/macros/increments.sql). The page can swap in other designs from [`project/designs/`](project/designs/).

| A build writes | A late award | A contradiction | A late move | Loads that are read twice |
| --- | --- | --- | --- | --- |
| All awards of the players with news | Right | Right | Right | Right |
| Delivered awards, with a dbt merge | Right | The withdrawn award stays, because a merge never deletes | Awards that are not delivered again keep their old team | Right |
| Awards newer than the newest one | Lost. The build reports no error, and only the tests notice | The withdrawn award stays | Old awards keep their old team | Right |
| Delivered awards, appended | Right | The withdrawn award stays | Old awards keep their old team | Counted twice |

| The versions of a player | What goes wrong |
| --- | --- |
| Built again from all moves | Nothing |
| Current one closed, next one opened | A late move closes a version before it has begun, and the new version overlaps an old one. A late move into the current team is lost. Two moves of a player in one build or in one moment, a move that is read again after a newer one, a move that a later load contradicts, and the first award or move of a new player leave wrong or missing versions too |
| Built again, but matched with `BETWEEN` | An award in the moment of a move belongs to both versions and counts twice. The full refresh makes the same mistake, so both builds agree |

The last row is the reason why comparing the two builds is not enough. The intervals, the keys and the totals need their own questions.

Other tools of dbt solve other problems. A [snapshot](https://docs.getdbt.com/docs/build/snapshots) records what each run has seen, so nobody can build it again from the source, and a late move is lost. The [analytics lab](../analytics_dbt/README.md) uses one. `delete+insert` deletes only keys that come back, so it keeps a withdrawn award like a merge does. [`microbatch`](https://docs.getdbt.com/docs/build/incremental-microbatch) replaces whole days of event time. It finds a late award only inside its `lookback`, and a late move changes days that no load names.

## What the guarantee needs

- A load never changes. If a source corrects a page, the correction needs a new load.
- A build that dies is repeated with the same loads, and a full refresh as a full refresh, before anybody trusts the tables. Every table is either old or new after a kill, but the tables do not fit each other.
- One build runs at a time.
- All tables are built together. After you add a model or drop a table, start with a full refresh. The tests of the project compare the tables only with each other, so they can miss a staging table that has lost rows.
- An event and a move keep their ID, and a repeated delivery changes only `ingested_at`. If an ID arrives with two contents, none of them counts. `quarantine` shows such awards, and `move_variant` such moves.
- News about one player changes only the rows of this player. A rule that connects players, such as a rank, would need a larger set in `news`.
- Every award lies inside the calendar in `dbt_project.yml`. No move is older than `1900-01-01T00:00:00Z`, and every move is older than `9999-12-31T00:00:00Z`. Otherwise a test of the project fails.

What a build writes to `dim_player` and `fct_award` grows with the history of the players with news. What it reads still grows with the whole warehouse, because the views scan the staging tables and `team_points` is written again. This is cheap here. A large warehouse would cluster the staging tables by player and event, and replace only the days that changed.

## What a run publishes

| Dataset | Content |
| --- | --- |
| `dim_player`, `dim_date`, `fct_award`, `quarantine`, `team_points` | The backfilled warehouse |
| `builds` | What each build has read, how it ended, how many tests of the project ran and which found a problem |
| `states` | Every table after each build |

Nothing in them depends on the clock, so two runs with the same choices publish the same digest. The tests of the project only warn, because the exercise wants to show wrong results. Set `stop_on_failed_test` in `parameters.json`, and dbt skips everything behind a failed test and the run publishes nothing.

## How the check judges

The check never asks dbt whether a warehouse is right. It has other witnesses:

- The [ingestion stage](../ingestion/README.md) reads the same deliveries again. It publishes the input of this stage byte for byte, and it counts awards and points with its own SQL.
- [`reconcile.py`](reconcile.py) works out the right tables in plain Python.
- The [supervisor](project/main.py) fills the raw tables, runs each build in a process of its own and reads the tables with its own queries. All SQL of dbt passes through it, one statement at a time, so it can kill a build before any change, also between a deletion and the insertion that belongs to it.
- Each build says what it has found in its database, so a repair has to start from what a kill has left.
- [Larger feeds](larger_feed.py) are built in a wild order. Every load that a build must not read is replaced by a decoy, and the rows of players without news must keep the number of the build that wrote them.
- A design that is known to be wrong must fail exactly as predicted on paper. The tests of the dbt project must fail in these cases and in no other, and at least 15 of them must have run.

`tests/test_warehouse_checks.py` breaks the project in 88 ways and requires the matching check to notice. It also builds the same tables in other correct ways, and every check must still pass then.

## Change it

The page shows its evidence beside this source, so a test and the site build reject evidence of other code. A build may only touch players with news, so the check also rejects a design that writes everything again. It also kills a build before each of its changes. One of the 66 attempts must come after the last change, so up to 65 changes fit. A project with more of them, for example with four more views, needs a larger `KILLS` in `acceptance.py`. After a change here, in `ingestion/` or in `workspace_runner/`, record the evidence again:

```sh
.venv/bin/python -m warehouse.acceptance --output docs/evidence/warehouse.json
```

[`requirements.txt`](../workspace_runner/images/dbt/requirements.txt) of the image locks every package with its hash. The command in its first lines writes it again.

| Tests | Cover |
| --- | --- |
| `tests/test_warehouse_reconcile.py` | The calculation and the questions that judge a warehouse, and the difficult cases in the larger feeds |
| `tests/test_warehouse_checks.py` | The acceptance checks against broken projects, without Docker. Install [uv](https://docs.astral.sh/uv/) and set `STUDIO_TEST_DBT=1` |
| `tests/test_warehouse_lab.py` | The exercise, its API, the queries of the page and the recorded evidence |
| `tests/test_warehouse_story.mjs` | Every sentence and picture that the page can show |
| `tests/warehouse_smoke.py` | The local page in Chromium. Build the browser bundle first |

## Scope

- Every run starts with an empty database in the memory of its container. Within a run, the database outlives each build. A later run does not continue from an earlier snapshot.
- The checks kill processes. They do not cover a lost container, a full disk or a power failure.
- The moves of the players are a second synthetic source. No earlier stage ingests them.
- The database is DuckDB with one thread. The models use some of its own SQL, such as `from_json` and `qualify`, and have not run elsewhere.
- Nobody deletes players or awards in the source. Such a deletion would need an event of its own.
