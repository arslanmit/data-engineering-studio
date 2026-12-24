{{ config(materialized='table') }}

-- Which team earned the points? A player who moves later leaves them behind.
select
    award.date_key,
    version.team,
    count(*) as awards,
    count(distinct award.player) as players,
    cast(sum(award.points) as bigint) as points
from {{ ref('fct_award') }} as award
join {{ ref('dim_player') }} as version using (player_key)
group by award.date_key, version.team
