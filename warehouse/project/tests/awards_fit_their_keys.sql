-- A key can exist and still be wrong. The version must belong to the player and to the moment of the award.
select award.event_id
from {{ ref('fct_award') }} as award
join {{ ref('dim_player') }} as version using (player_key)
where award.player <> version.player
    or award.event_time < version.valid_from
    or award.event_time >= version.valid_to
    or award.date_key <> cast(award.event_time as date)
