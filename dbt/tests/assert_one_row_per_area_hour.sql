-- The grain of fct_hourly_demand is one row per area per hour.
-- This test returns every area-hour that appears more than once.
-- dbt passes the test when it returns no rows.

select area, hour_utc, count(*) as n
from {{ ref('fct_hourly_demand') }}
group by area, hour_utc
having count(*) > 1
