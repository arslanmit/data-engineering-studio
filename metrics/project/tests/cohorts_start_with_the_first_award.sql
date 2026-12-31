-- The star schema knows the UTC day of each award. A player belongs to the cohort of the first one, whatever happens to it.
with started as (
    select cohort_day, count(*) as players
    from (select player, min(date_key) as cohort_day from {{ ref('fct_award') }} group by player)
    group by cohort_day
),

reported as (
    select cohort_day, players
    from {{ ref('cohort_day') }}
    where day_number = 0
)

select *
from started
full join reported using (cohort_day)
where started.players is distinct from reported.players
