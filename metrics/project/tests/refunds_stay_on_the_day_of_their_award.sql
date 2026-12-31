-- A refund takes points back from the day on which its award was earned, and from no other day.
with taken_back as (
    select award.date_key, sum(refund.points) as points
    from {{ ref('refund') }} as refund
    join {{ ref('fct_award') }} as award using (event_id)
    where refund.state = 'counts'
    group by award.date_key
),

reported as (
    select cohort_day + day_number as date_key, sum(refunded_points) as points
    from {{ ref('cohort_day') }}
    group by all
)

select date_key
from taken_back
full join reported using (date_key)
where coalesce(taken_back.points, 0) <> coalesce(reported.points, 0)
