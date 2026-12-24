{{ config(materialized='incremental', incremental_strategy='delete+insert', unique_key='load') }}

select load, move_id, player, team, strptime(moved_at, '%Y-%m-%dT%H:%M:%SZ') as moved_at
from {{ source('ingestion', 'raw_moves') }}
where {{ in_range() }}
