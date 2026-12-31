-- Leave out the awards that were taken back completely. A player whose first award is refunded moves into a later cohort
-- then, or disappears.
with taken_back as (
    select event_id, sum(points) as points
    from {{ ref('refund') }}
    where state = 'counts'
    group by event_id
),

award as (
    select event_id, player, points, {{ day_of('event_time') }} as award_day
    from {{ ref('fct_award') }}
    where event_id not in (
        select event_id
        from {{ ref('fct_award') }}
        join taken_back using (event_id)
        where taken_back.points >= fct_award.points
    )
),

cohort as (
    select player, min(award_day) as cohort_day
    from award
    group by player
)

select
    cohort.cohort_day,
    cast(award.award_day - cohort.cohort_day as integer) as day_number,
    count(distinct award.player) as players,
    count(*) as awards,
    cast(sum(award.points) as bigint) as gross_points,
    cast(coalesce(sum(taken_back.points), 0) as bigint) as refunded_points,
    cast(sum(award.points) - coalesce(sum(taken_back.points), 0) as bigint) as net_points,
    {{ var('build') }} as build
from award
join cohort using (player)
left join taken_back using (event_id)
group by cohort.cohort_day, award.award_day
