-- Mart: demand and temperature side by side. One row per area per hour (UTC).
--
-- We start from the demand table and attach the temperature (a LEFT JOIN), so no
-- demand hour is ever lost. If weather is missing for an hour, temperature_c is
-- empty, and a test tells us about it.
--
-- The join key is (area, hour_utc), the grain of both tables. Both have exactly
-- one row per key, so the join cannot multiply rows. A test checks that too.

select
    d.area,
    d.hour_utc,
    d.demand_mwh,
    d.forecast_mwh,
    d.is_provisional,
    w.temperature_c
from {{ ref('fct_hourly_demand') }} as d
left join {{ ref('fct_hourly_weather') }} as w
    on d.area = w.area
   and d.hour_utc = w.hour_utc
order by d.area, d.hour_utc
