{{ config(materialized='table') }}

select
    md5(player_id) as player_key,
    player_id,
    signup_date,
    variant,
    country
from {{ ref('stg_player_profiles') }}

union all

select 'unknown', 'unknown', cast(null as date), 'unknown', 'unknown'
