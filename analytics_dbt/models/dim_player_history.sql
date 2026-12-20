{{ config(materialized='table') }}

select
    {{ version_key('player_id', 'dbt_valid_from') }} as version_key,
    player_id,
    country,
    dbt_valid_from as valid_from,
    dbt_valid_to as valid_to
from {{ ref('player_profile_history') }}

union all

select 'unknown', 'unknown', 'unknown', timestamp '1900-01-01', cast(null as timestamp)
