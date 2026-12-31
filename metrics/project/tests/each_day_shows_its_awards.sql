-- The players, awards and points of each day, worked out again from the days that the star schema knows. If a day began at another
-- moment, the totals would still be right, and both reports would show the same wrong days.
with award as (
    select player, points, date_key, min(date_key) over (partition by player) as cohort_day
    from {{ ref('fct_award') }}
),

earned as (
    select
        cohort_day,
        date_key - cohort_day as day_number,
        count(distinct player) as players,
        count(*) as awards,
        sum(points) as gross_points
    from award
    group by cohort_day, date_key
)

select cohort_day, day_number
from earned
full join {{ ref('cohort_day') }} as reported using (cohort_day, day_number)
where coalesce(earned.players, 0) <> coalesce(reported.players, 0)
    or coalesce(earned.awards, 0) <> coalesce(reported.awards, 0)
    or coalesce(earned.gross_points, 0) <> coalesce(reported.gross_points, 0)
