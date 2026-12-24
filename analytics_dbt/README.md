# Gaming analytics engineering lab

This dbt project builds a star schema from 64 fictional players and 2,682 synthetic events dated January 1 to February 15, 2026. The public SQL exercises use the same event and player fixtures. Run the complete state transition with Python 3.12 and uv.

```sh
bash analytics_dbt/check.sh
```

The check uses a temporary project copy and DuckDB database, and then removes both. The package pins for this check are independent of the portfolio's other Python tasks. The seed generator is deterministic and can regenerate both public event fixtures.

```sh
python3 analytics_dbt/generate_seeds.py
```

## Model grains and lineage

```mermaid
flowchart LR
  E[events seed] --> ST[stg_events]
  P[players seed] --> PL[stg_player_profiles]
  C[profile_updates seed] --> PL
  PL --> D1[dim_player_current · SCD1]
  PL --> S[player_profile_history snapshot]
  S --> D2[dim_player_history · SCD2]
  ST --> DT[dim_event_date]
  ST --> F[fct_player_event · merge]
  D1 --> F
  D2 --> F
  F --> M[mart_daily_game_kpis]
  DT --> M
```

| Relation | Grain | Behavior |
| --- | --- | --- |
| `dim_player_current` | One row per player | Replaces current attributes while retaining the player surrogate key |
| `dim_player_history` | One row per player version | Preserves observed versions from the snapshot. Version ranges include the start and exclude the end |
| `dim_event_date` | One row per observed UTC date | Adds week and month attributes |
| `fct_player_event` | One row per event ID | Merges inserts, event corrections and resolved dimensions. Enforces its column names and data types |
| `mart_daily_game_kpis` | One row per UTC date | Counts distinct active and paying players, sums purchase USD cents and calculates net economy coins |

The `version_key` macro combines player ID with the source effective timestamp to produce a deterministic surrogate. An unknown dimension member keeps an event queryable while its profile is missing. A later run repairs both keys when source data can resolve them. The teaching fixture only models profile changes observed by the snapshot, and its effective timestamps must advance for updates. A production design may need ordered change data capture for changes that occur between snapshots. The [warehouse backfill](../warehouse/README.md) builds its versions from such a log.

The incremental SQL compares all relevant payload and resolved key values against the fact table. Then dbt merges only changes and new IDs. This scan-and-diff approach demonstrates out-of-order events, corrected purchases and late dimensions without depending on an event-time watermark. Its whole-source scan suits the small fixture. For larger sources, feed changed event IDs and affected player/time ranges from ingestion metadata and batch only those keys. Deletion and tombstone handling would need an explicit source contract and model strategy.

## Verification evidence

On December 20, 2026, the isolated test ran four builds with 43 successful resources per build, including 32 data tests. The Python checks independently verified the following.

1. The initial build produced 2,682 event facts, 65 current dimension rows and 65 history rows including unknown members, plus 46 daily mart rows.
2. A prior-date event inserted successfully, the same purchase ID kept its updated amount, and an event with a missing player resolved to unknown keys. The event count increased by two.
3. The player profile arrived and both foreign keys resolved to the Canadian player. Separately, a profile changed from US to DE. The Type 1 row showed DE. Type 2 retained both versions. Events on either side of February 1 matched their respective versions.
4. The replay produced identical fact, dimension and mart rows. The test also generated the dbt catalog and checked the fact's contract and lineage in the compiled manifest. A fifth, deliberately incompatible build failed at the contract when amount_cents was declared as text.

Model contracts verify the output shape. Data tests verify event types, IDs, foreign keys, non-overlapping historical intervals, source-to-mart revenue and economy signs. The source and generated data describe fictional players and outcomes for training.

[dbt seeds](https://docs.getdbt.com/docs/build/seeds) · [Incremental model configuration](https://docs.getdbt.com/docs/build/incremental-models) · [DuckDB adapter](https://github.com/duckdb/dbt-duckdb)
