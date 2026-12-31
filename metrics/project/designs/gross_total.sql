-- A fault for the acceptance check: every day of SQL is right, and its totals forget the refunds.
select
    cohort_day,
    cast(sum(players) filter (where day_number = 0) as bigint) as players,
    cast(sum(awards) as bigint) as awards,
    cast(sum(gross_points) as bigint) as gross_points,
    cast(sum(refunded_points) as bigint) as refunded_points,
    cast(sum(gross_points) as bigint) as net_points,
    sum(gross_points) / sum(players) filter (where day_number = 0) as net_points_per_player
from {{ ref('cohort_day') }}
group by cohort_day
