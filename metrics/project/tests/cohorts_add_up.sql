-- The cohorts hold every award of the star schema once, and every refund that counts once.
select *
from (
    select
        coalesce(sum(awards), 0) as awards,
        coalesce(sum(gross_points), 0) as gross_points,
        coalesce(sum(refunded_points), 0) as refunded_points,
        coalesce(sum(net_points), 0) as net_points
    from {{ ref('cohort_day') }}
) as reported
cross join (select count(*) as awards, coalesce(sum(points), 0) as points from {{ ref('fct_award') }}) as earned
cross join (select coalesce(sum(points), 0) as points from {{ ref('refund') }} where state = 'counts') as taken_back
where reported.awards <> earned.awards
    or reported.gross_points <> earned.points
    or reported.refunded_points <> taken_back.points
    or reported.net_points <> earned.points - taken_back.points
