{{ config(materialized='incremental', incremental_strategy='replace_players') }}

-- One row for each award, with the version of the player that was valid when the award was earned.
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
    and award.player in (select player from {{ ref('news') }})
