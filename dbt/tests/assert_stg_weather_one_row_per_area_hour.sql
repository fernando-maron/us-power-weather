-- Same for weather: one row per area and hour. No rows = pass.

select area, hour_utc, count(*) as n
from {{ ref('stg_weather_hourly') }}
group by area, hour_utc
having count(*) > 1
