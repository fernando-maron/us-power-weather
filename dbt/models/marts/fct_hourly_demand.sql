-- Gold: one row per area per hour (UTC), with actual demand and EIA's
-- day-ahead forecast side by side.
--
-- Silver has two rows per hour (type D = demand, type DF = forecast).
-- Here we turn them into two columns. There is one row of each type per
-- hour, so max() just picks that row's value.
--
-- Hours that only have a forecast stay in, with demand_mwh empty.
-- Gaps in EIA's data stay empty too: we never fill them.

select
    area,
    hour_utc,
    cast(hour_utc as date)  as date_utc,
    hour(hour_utc)         as hour_of_day,
    max(value_mwh) filter (where type = 'D')           as demand_mwh,
    max(value_mwh) filter (where type = 'DF')          as forecast_mwh,
    bool_or(is_provisional) filter (where type = 'D')  as is_provisional
from {{ source('silver', 'eia_demand') }}
group by area, hour_utc
order by area, hour_utc
