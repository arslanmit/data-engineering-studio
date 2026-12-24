-- The versions show every move and nothing else. Of two moves in one moment, the higher ID counts.
with move as (
    select player, team, moved_at
    from {{ ref('move_variant') }}
    where variants = 1
    qualify row_number() over (partition by player, moved_at order by move_id desc) = 1
)

-- From the moment of a move on, its player belongs to the new team.
select move.player, move.moved_at
from move
left join {{ ref('dim_player') }} as version
    on version.player = move.player and version.valid_from <= move.moved_at and move.moved_at < version.valid_to
where version.team is distinct from move.team

union all

-- Every version starts with a move into its team, except the time before the first one.
select version.player, version.valid_from
from {{ ref('dim_player') }} as version
left join move on move.player = version.player and move.moved_at = version.valid_from
where version.team is distinct from move.team
    and (version.team, version.valid_from) is distinct from ('Unknown', timestamp '1900-01-01')
