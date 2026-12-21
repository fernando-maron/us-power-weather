-- Hours that had not started at the fetch time are model values, not
-- observations, and staging must drop them. No rows = pass.

select area, hour_utc, fetched_at
from {{ ref('stg_weather_hourly') }}
where hour_utc > fetched_at
