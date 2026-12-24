{{ config(materialized='incremental', incremental_strategy='append') }}

-- Append the awards that are newer than the newest stored one. The dbt documentation of "this" shows the same filter.
select
    award.event_id,
    version.player_key,
    cast(award.event_time as date) as date_key,
    award.player,
    award.points,
    award.event_time,
    {{ var('build') }} as build
from {{ ref('award_variant') }} as award
left join {{ ref('dim_player') }} as version
    on version.player = award.player and {{ valid_at('award.event_time', 'version') }}
where award.variants = 1
{% if is_incremental() %}
    and award.event_time > (select max(event_time) from {{ this }})
{% endif %}
