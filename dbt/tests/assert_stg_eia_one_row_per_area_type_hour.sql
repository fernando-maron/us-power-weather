-- Staging keeps the latest fetch of each hour, so an area, type and hour must
-- appear once. Returns the ones that appear more than once. No rows = pass.

select area, type, hour_utc, count(*) as n
from {{ ref('stg_eia_demand') }}
group by area, type, hour_utc
having count(*) > 1
