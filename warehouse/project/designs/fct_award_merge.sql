{{ config(materialized='incremental', incremental_strategy='merge', unique_key='event_id') }}

-- Merge the awards that these loads deliver. A merge updates and inserts, but it never deletes.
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
    and award.event_id in (select event_id from {{ ref('stg_delivery') }} where {{ in_range() }})
