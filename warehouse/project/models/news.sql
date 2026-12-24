-- The players about whom these loads say anything. A contradiction can take an award from a player whom only an
-- earlier load has named, so every variant of the event counts.
select player
from {{ ref('stg_delivery') }}
where event_id in (select event_id from {{ ref('stg_delivery') }} where {{ in_range() }})

union

select player
from {{ ref('stg_move') }}
where move_id in (select move_id from {{ ref('stg_move') }} where {{ in_range() }})
