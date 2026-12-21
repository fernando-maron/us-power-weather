-- Dimension: the 24 hours of a day, in UTC (0 to 23).
--
-- It never changes, so there is no source: range(24) makes the numbers 0..23.
-- "Hour of day" here is UTC. A local-time version (using the time zone in
-- dim_region) is a later idea: 18:00 UTC is evening in London, lunch in Los Angeles.

select
    hour_of_day,
    lpad(cast(hour_of_day as varchar), 2, '0') || ':00' as hour_label
from range(24) as t(hour_of_day)
order by hour_of_day
