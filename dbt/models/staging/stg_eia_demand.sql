-- Staging: EIA demand, cleaned. One row per area, type and hour.
--
-- Bronze keeps every fetch, so one hour can appear many times (EIA revises
-- recent hours). Here we keep the latest fetch of each hour, turn the text
-- "value" into a number, and flag provisional hours (still young when we last
-- fetched them). Read it from the inside out:
--   raw   : one row per bronze file, with the list of rows inside it
--   typed : one row per hour per fetch, with proper types
--   final : the latest fetch of each hour wins
-- A value that is not a number makes the CAST fail: the build stops loudly.

with raw as (
    select fetched_at, unnest(rows) as r
    from {{ source('bronze', 'eia') }}
),

typed as (
    select
        r.respondent                       as area,
        r.type                             as type,
        strptime(r.period, '%Y-%m-%dT%H')  as hour_utc,
        cast(r.value as double)            as value_mwh,
        cast(fetched_at as timestamp)      as fetched_at
    from raw
)

select
    area,
    type,
    hour_utc,
    value_mwh,
    fetched_at,
    (fetched_at - hour_utc) < interval '{{ var("provisional_days") }} days' as is_provisional
from typed
qualify row_number() over (
    partition by area, type, hour_utc order by fetched_at desc
) = 1
order by area, type, hour_utc
