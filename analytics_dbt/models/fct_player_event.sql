{{ config(
    materialized='incremental',
    incremental_strategy='merge',
    unique_key='event_id',
    on_schema_change='fail'
) }}

with resolved as (
    select
        ev.event_id,
        ev.player_id,
        ev.event_at,
        cast(ev.event_at as date) as date_key,
        ev.event_type,
        ev.amount_cents,
        ev.coins,
        coalesce(current_profile.player_key, 'unknown') as player_key,
        coalesce(history.version_key, 'unknown') as version_key
    from {{ ref('stg_events') }} as ev
    left join {{ ref('dim_player_current') }} as current_profile on ev.player_id = current_profile.player_id
    left join {{ ref('dim_player_history') }} as history
        on ev.player_id = history.player_id
        and ev.event_at >= history.valid_from
        and (history.valid_to is null or ev.event_at < history.valid_to)
)
select resolved.*
from resolved
{% if is_incremental() %}
where not exists (
    select 1
    from {{ this }} as existing
    where existing.event_id = resolved.event_id
        and existing.player_id = resolved.player_id
        and existing.event_at = resolved.event_at
        and existing.event_type = resolved.event_type
        and existing.amount_cents = resolved.amount_cents
        and existing.coins = resolved.coins
        and existing.player_key = resolved.player_key
        and existing.version_key = resolved.version_key
)
{% endif %}
