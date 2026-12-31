-- No award can lose more points than it had, and no refund can give points. Otherwise the source of the refunds is wrong.
select event_id
from {{ ref('fct_award') }} as award
join {{ ref('refund') }} as refund using (event_id)
where refund.state = 'counts'
group by event_id
having sum(refund.points) > any_value(award.points) or min(refund.points) <= 0
