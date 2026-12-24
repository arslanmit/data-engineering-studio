{{ config(materialized='table') }}

select
    cast(day as date) as date_key,
    cast(date_trunc('week', day) as date) as week_start,
    cast(date_trunc('month', day) as date) as month_start
from range(timestamp '{{ var("calendar_start") }}', timestamp '{{ var("calendar_end") }}', interval 1 day) as calendar(day)
