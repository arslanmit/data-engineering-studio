select event_id
from {{ ref('stg_events') }}
where
    amount_cents < 0
    or (event_type <> 'purchase' and amount_cents <> 0)
    or (event_type = 'coin_earned' and coins <= 0)
    or (event_type = 'coin_spent' and coins >= 0)
    or (event_type not in ('coin_earned', 'coin_spent') and coins <> 0)
