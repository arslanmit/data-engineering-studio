-- One row for each different content of a refund, and whether it counts. A refund with two contents contradicts itself,
-- so none of them counts. A refund without its award waits until the award arrives.
with content as (
    select refund_id, event_id, points, refunded_at, min(ingested_at) as ingested_at
    from {{ ref('stg_refund') }}
    group by refund_id, event_id, points, refunded_at
)

select
    content.*,
    case
        when count(*) over (partition by refund_id) > 1 then 'contradiction'
        when award.event_id is null then 'no award'
        else 'counts'
    end as state
from content
left join {{ ref('fct_award') }} as award using (event_id)
