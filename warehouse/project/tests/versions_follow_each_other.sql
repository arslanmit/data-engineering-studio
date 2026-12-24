-- The versions of a player cover all time, without a gap and without an overlap.
select *
from (
    select
        *,
        lag(valid_to, 1, timestamp '1900-01-01') over versions as expected_from,
        lead(valid_from, 1, timestamp '9999-12-31') over versions as expected_to
    from {{ ref('dim_player') }}
    window versions as (partition by player order by valid_from)
)
-- A version without an end is wrong as well, so no comparison may pass over an empty value.
where (valid_from < valid_to) is not true
    or valid_from is distinct from expected_from
    or valid_to is distinct from expected_to
