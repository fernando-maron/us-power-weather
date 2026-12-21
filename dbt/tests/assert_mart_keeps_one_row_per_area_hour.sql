-- The join must not multiply rows: the mart has exactly as many rows as the
-- demand table. Returns one row (with both counts) if they differ.

select d.n as demand_rows, m.n as mart_rows
from (select count(*) as n from {{ ref('fct_hourly_demand') }}) as d
cross join (select count(*) as n from {{ ref('mart_demand_vs_weather') }}) as m
where d.n <> m.n
