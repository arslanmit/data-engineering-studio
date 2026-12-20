select event_id, player_id, event_at, event_type, amount_cents, coins
from {{ ref('events') }}
