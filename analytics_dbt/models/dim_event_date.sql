{{ config(materialized='table') }}

select
    cast(event_at as date) as date_key,
    cast(date_trunc('week', event_at) as date) as week_start,
    cast(date_trunc('month', event_at) as date) as month_start
from {{ ref('stg_events') }}
group by all
