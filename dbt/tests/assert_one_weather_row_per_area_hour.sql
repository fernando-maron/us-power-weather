-- The grain of fct_hourly_weather is one row per area per hour.
-- Returns every area-hour that appears more than once. No rows = test passes.

select area, hour_utc, count(*) as n
from {{ ref('fct_hourly_weather') }}
group by area, hour_utc
having count(*) > 1
