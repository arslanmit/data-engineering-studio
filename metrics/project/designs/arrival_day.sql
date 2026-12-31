-- Book a refund on the day on which it arrives. Nothing in the past ever changes then, and days on which a cohort has
-- earned nothing can lose points.
with award as (
    select event_id, player, points, {{ day_of('event_time') }} as award_day
    from {{ ref('fct_award') }}
),

cohort as (
    select player, min(award_day) as cohort_day
    from award
    group by player
),

entry as (
    select player, award_day as entry_day, 1 as awards, points as gross_points, 0 as refunded_points
    from award

    union all

    select award.player, {{ day_of('refund.ingested_at') }}, 0, 0, refund.points
    from {{ ref('refund') }} as refund
    join award using (event_id)
    where refund.state = 'counts'
)

select
    cohort.cohort_day,
    cast(entry.entry_day - cohort.cohort_day as integer) as day_number,
    count(distinct entry.player) filter (where entry.awards = 1) as players,
    cast(sum(entry.awards) as bigint) as awards,
    cast(sum(entry.gross_points) as bigint) as gross_points,
    cast(sum(entry.refunded_points) as bigint) as refunded_points,
    cast(sum(entry.gross_points) - sum(entry.refunded_points) as bigint) as net_points,
    {{ var('build') }} as build
from entry
join cohort using (player)
group by cohort.cohort_day, entry.entry_day
