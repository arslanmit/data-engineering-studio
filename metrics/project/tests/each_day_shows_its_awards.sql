-- The players, awards and points of each day, worked out again from the days that the star schema knows. If a day began at another
-- moment, the totals would still be right, and both reports would show the same wrong days. A day without awards has no row.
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
where earned.awards is null
    or earned.players is distinct from reported.players
    or earned.awards is distinct from reported.awards
    or earned.gross_points is distinct from reported.gross_points
