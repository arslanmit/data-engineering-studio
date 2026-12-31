{{ config(materialized='incremental', incremental_strategy='delete+insert', unique_key='load') }}

-- Every refund that these loads deliver. Repeats and contradictions stay visible here.
select
    load,
    refund_id,
    event_id,
    points,
    strptime(refunded_at, '%Y-%m-%dT%H:%M:%SZ') as refunded_at,
    strptime(ingested_at, '%Y-%m-%dT%H:%M:%SZ') as ingested_at
from {{ source('refunds', 'raw_refunds') }}
where {{ in_range() }}
