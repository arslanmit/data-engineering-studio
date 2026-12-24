select *, count(*) over (partition by move_id) as variants
from (
    select distinct move_id, player, team, moved_at
    from {{ ref('stg_move') }}
)
