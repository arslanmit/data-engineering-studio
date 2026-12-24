-- No join may lose points or count them twice.
select *
from (
    select coalesce(sum(points), 0) as points, coalesce(sum(awards), 0) as awards from {{ ref('team_points') }}
) as reported
cross join (
    select coalesce(sum(points), 0) as points, count(*) as awards from {{ ref('award_variant') }} where variants = 1
) as delivered
where reported.points <> delivered.points or reported.awards <> delivered.awards
