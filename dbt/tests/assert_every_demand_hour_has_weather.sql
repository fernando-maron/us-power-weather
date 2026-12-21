-- Every hour that has demand must also have a temperature.
-- Returns the hours that have demand but no temperature. No rows = test passes.

select area, hour_utc
from {{ ref('mart_demand_vs_weather') }}
where demand_mwh is not null
  and temperature_c is null
