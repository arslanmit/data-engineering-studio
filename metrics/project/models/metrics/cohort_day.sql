-- One row for each cohort and each day on which it earned awards. This view is the only definition of these metrics.
-- Every report reads it, so two reports of the same build cannot mean different things by the same word.
with award as (
    select event_id, player, points, {{ day_of('event_time') }} as award_day
    from {{ ref('fct_award') }}
),

cohort as (
    -- The first award puts a player into a cohort, even if somebody takes its points back later.
    select player, min(award_day) as cohort_day
    from award
    group by player
),

taken_back as (
    -- An award can be refunded in parts. Add them up before the join, or the award counts once for each part.
    select event_id, sum(points) as points
    from {{ ref('refund') }}
    where state = 'counts'
    group by event_id
)

select
    cohort.cohort_day,
    cast(award.award_day - cohort.cohort_day as integer) as day_number,
    count(distinct award.player) as players,
    count(*) as awards,
    cast(sum(award.points) as bigint) as gross_points,
    -- A refund belongs to the day of its award, whenever it happened and whenever it arrived.
    cast(coalesce(sum(taken_back.points), 0) as bigint) as refunded_points,
    cast(sum(award.points) - coalesce(sum(taken_back.points), 0) as bigint) as net_points,
    {{ var('build') }} as build
from award
join cohort using (player)
left join taken_back using (event_id)
group by cohort.cohort_day, award.award_day
