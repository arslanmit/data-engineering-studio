{{ config(materialized='incremental', incremental_strategy='delete+insert', unique_key='load') }}

-- Every delivery on the pages of these loads. Repeats and contradictions stay visible here.
with delivery as (
    select load, unnest(from_json(body, '{"deliveries": [{
        "event_id": "VARCHAR", "player": "INTEGER", "points": "BIGINT", "event_time": "VARCHAR",
        "schema_version": "INTEGER", "source_partition": "INTEGER"
    }]}').deliveries, recursive := true)
    from {{ source('ingestion', 'raw_pages') }}
    where {{ in_range() }}
)

select * replace (strptime(event_time, '%Y-%m-%dT%H:%M:%SZ') as event_time)
from delivery
