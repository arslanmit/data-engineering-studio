select a.player_id
from {{ ref('dim_player_history') }} as a
join {{ ref('dim_player_history') }} as b
    on a.player_id = b.player_id
    and a.version_key < b.version_key
    and (a.valid_to is null or a.valid_to > b.valid_from)
    and (b.valid_to is null or b.valid_to > a.valid_from)
