select
    players.player_id,
    players.signup_date,
    players.variant,
    players.country,
    coalesce(updates.effective_at, cast(players.signup_date as timestamp)) as source_updated_at
from {{ ref('players') }} as players
left join {{ ref('profile_updates') }} as updates using (player_id)
