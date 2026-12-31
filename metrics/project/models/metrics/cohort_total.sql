-- One row for each cohort. Everybody in it was there on day 0, so that day gives its size. Players of several days must
-- not be added up. The ratio comes last, from the totals, because an average of ratios answers no question.
select
    cohort_day,
    cast(sum(players) filter (where day_number = 0) as bigint) as players,
    cast(sum(awards) as bigint) as awards,
    cast(sum(gross_points) as bigint) as gross_points,
    cast(sum(refunded_points) as bigint) as refunded_points,
    cast(sum(net_points) as bigint) as net_points,
    sum(net_points) / sum(players) filter (where day_number = 0) as net_points_per_player
from {{ ref('cohort_day') }}
group by cohort_day
