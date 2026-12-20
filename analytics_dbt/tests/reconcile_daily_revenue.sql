with expected as (
    select
        cast(event_at as date) as date_key,
        sum(case when event_type = 'purchase' then amount_cents else 0 end) as revenue_cents
    from {{ ref('stg_events') }}
    group by 1
)
select coalesce(expected.date_key, actual.date_key) as date_key
from expected
full join {{ ref('mart_daily_game_kpis') }} as actual using (date_key)
where expected.revenue_cents is distinct from actual.revenue_cents
