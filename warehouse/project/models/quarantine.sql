-- Events that contradict themselves. Nothing here can tell which variant is right, so none of them counts.
select * exclude (variants)
from {{ ref('award_variant') }}
where variants > 1
