-- A refund takes points back from the day on which its award was earned, in the cohort of its player, and from no other day.
with award as (
    select event_id, date_key, min(date_key) over (partition by player) as cohort_day
    from {{ ref('fct_award') }}
),

taken_back as (
    select award.cohort_day, award.date_key - award.cohort_day as day_number, sum(refund.points) as points
    from {{ ref('refund') }} as refund
    join award using (event_id)
    where refund.state = 'counts'
    group by award.cohort_day, award.date_key
)

select cohort_day, day_number
from taken_back
full join {{ ref('cohort_day') }} as reported using (cohort_day, day_number)
where coalesce(taken_back.points, 0) <> coalesce(reported.refunded_points, 0)
    or reported.net_points is distinct from reported.gross_points - reported.refunded_points
