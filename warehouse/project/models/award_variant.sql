-- What the deliveries say about each event, without repeats. An event with two variants contradicts itself.
select *, count(*) over (partition by event_id) as variants
from (
    select distinct event_id, player, points, event_time, schema_version, source_partition
    from {{ ref('stg_delivery') }}
)
