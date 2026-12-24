{{ config(materialized='incremental', incremental_strategy='merge', unique_key='player_key') }}
-- depends_on: {{ ref('stg_move') }}

{% if is_incremental() %}
-- Close the current version of a player who moves, and open the next one. This expects that moves arrive in order and only
-- once, that none of them is contradicted later, and that a build brings one move at most for each player. It also expects
-- that the table already knows every player who moves or gets an award.
with arrived as (
    select player, team, moved_at
    from {{ ref('move_variant') }}
    where variants = 1
        and move_id in (select move_id from {{ ref('stg_move') }} where {{ in_range() }})
),

latest as (
    select * from {{ this }} where valid_to = timestamp '9999-12-31'
)

select latest.* replace (arrived.moved_at as valid_to, {{ var('build') }} as build)
from latest
join arrived using (player)
where arrived.team <> latest.team

union all

select
    md5(concat_ws('|', arrived.player, arrived.moved_at)),
    arrived.player,
    arrived.team,
    arrived.moved_at,
    timestamp '9999-12-31',
    {{ var('build') }}
from arrived
left join latest using (player)
where arrived.team is distinct from latest.team

{% else %}
-- One row for each time that a player spent in a team. The start belongs to it, the end does not.
with move as (
    -- Of two moves in the same moment, the one with the higher ID counts.
    select player, team, moved_at as valid_from
    from {{ ref('move_variant') }}
    where variants = 1
    qualify row_number() over (partition by player, moved_at order by move_id desc) = 1
),

start as (
    select player, team, valid_from from move
    union all
    -- Nobody knows the team before the first move. An award from that time must not get lost.
    select player, 'Unknown', timestamp '1900-01-01'
    from (select player from move union select player from {{ ref('award_variant') }} where variants = 1)
    where player not in (select player from move where valid_from = timestamp '1900-01-01')
),

change as (
    -- A move into the same team changes nothing.
    select *
    from start
    qualify team is distinct from lag(team) over (partition by player order by valid_from)
)

select
    md5(concat_ws('|', player, valid_from)) as player_key,
    player,
    team,
    valid_from,
    lead(valid_from, 1, timestamp '9999-12-31') over (partition by player order by valid_from) as valid_to,
    {{ var('build') }} as build
from change
where player in (select player from {{ ref('news') }})
{% endif %}
