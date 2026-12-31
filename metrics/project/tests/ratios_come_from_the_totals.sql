-- The points per player are the points that a cohort has left, divided by its size. An average of ratios would be another number.
-- Every cohort has players, so one without this number does not exist.
select *
from {{ ref('cohort_total') }}
where net_points_per_player is null
    or net_points_per_player is distinct from net_points / players
