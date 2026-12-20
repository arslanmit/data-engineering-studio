{{ config(materialized='table') }}

select
    dates.date_key,
    count(distinct facts.player_id) as dau,
    count(distinct facts.player_id) filter (where facts.event_type = 'purchase') as paying_players,
    cast(sum(case when facts.event_type = 'purchase' then facts.amount_cents else 0 end) as bigint)
        as revenue_cents,
    cast(sum(facts.coins) as bigint) as net_coins
from {{ ref('fct_player_event') }} as facts
join {{ ref('dim_event_date') }} as dates using (date_key)
group by dates.date_key
