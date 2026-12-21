-- Staging: Open-Meteo temperature, cleaned. One row per area and hour.
--
-- Open-Meteo answers with two parallel lists (hourly.time and
-- hourly.temperature_2m): the n-th time goes with the n-th temperature.
--   raw   : one row per bronze file; keep the two lists
--   hours : two unnest() in one SELECT run in lockstep: one row per hour
--   typed : text time -> timestamp, value -> number
--   final : drop hours that had not started at the fetch time (the archive
--           fills them with model values), then the latest fetch wins.
-- WHERE runs before QUALIFY, so an hour dropped as "future" in an early fetch
-- comes back from a later fetch. A missing temperature stays empty.

with raw as (
    select area, cast(fetched_at as timestamp) as fetched_at, response.hourly as h
    from {{ source('bronze', 'open-meteo') }}
),

hours as (
    select area, fetched_at, unnest(h.time) as time_text, unnest(h.temperature_2m) as temp
    from raw
),

typed as (
    select
        area,
        strptime(time_text, '%Y-%m-%dT%H:%M')  as hour_utc,
        cast(temp as double)                   as temperature_c,
        fetched_at
    from hours
)

select area, hour_utc, temperature_c, fetched_at
from typed
where hour_utc <= fetched_at
qualify row_number() over (
    partition by area, hour_utc order by fetched_at desc
) = 1
order by area, hour_utc
