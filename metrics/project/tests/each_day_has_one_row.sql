-- A cohort has one row for each day. Two rows could still add up to the right totals, and every report would repeat them.
select cohort_day, day_number
from {{ ref('cohort_day') }}
group by cohort_day, day_number
having count(*) > 1
