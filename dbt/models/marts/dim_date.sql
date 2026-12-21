-- Dimension: one row per UTC date.
--
-- We build the calendar from the data itself: from the first date in the
-- two fact tables to a week after the last one. When the facts grow (a
-- backfill, new days), this table grows with them. Nothing to edit.
--
-- generate_series makes one timestamp per day, unnest turns that list into rows.

with bounds as (
    select
        min(date_utc) as first_date,
        max(date_utc) as last_date
    from (
        select date_utc from {{ ref('fct_hourly_demand') }}
        union all
        select date_utc from {{ ref('fct_hourly_weather') }}
    )
),

days as (
    select cast(unnest(generate_series(first_date, last_date + 7, interval 1 day)) as date) as date_utc
    from bounds
)

select
    date_utc,
    year(date_utc)                       as year,
    month(date_utc)                      as month,
    monthname(date_utc)                  as month_name,
    isodow(date_utc)                     as day_of_week,
    dayname(date_utc)                    as day_name,
    isodow(date_utc) in (6, 7)           as is_weekend
from days
order by date_utc
