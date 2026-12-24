-- Every event that does not contradict itself is stored, and nothing else is.
select event_id
from (select * from {{ ref('award_variant') }} where variants = 1) as delivered
full join {{ ref('fct_award') }} as stored using (event_id, player, points, event_time)
where delivered.variants is null or stored.build is null
