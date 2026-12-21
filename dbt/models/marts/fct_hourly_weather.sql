-- Gold: one row per area per hour (UTC) with the air temperature in degrees Celsius.
--
-- Silver already has exactly this grain, so this model only selects the columns.
-- It exists so that every table the analysis uses comes from gold, and so that
-- dbt tests the grain. Hours that had not happened yet when we fetched were
-- already dropped in silver. A missing temperature stays empty: we never fill it.

select
    area,
    hour_utc,
    cast(hour_utc as date)  as date_utc,
    hour(hour_utc)         as hour_of_day,
    temperature_c
from {{ source('silver', 'weather_hourly') }}
order by area, hour_utc
