# 1. A star schema, plus one wide mart for the question

Status: accepted (2026-12-15), built in rounds 1 to 3.

## Context

The project answers one question: how does weather drive electricity demand?
The data has two kinds of measurements, both one value per area per hour:
demand (and EIA's forecast) and air temperature. It also has descriptions that
do not change by the hour: what an area is, which city stands for it, which time
zone it is in.

## Options

1. **One big wide table.** Demand, temperature and every description in one
   table. Simple to query, but the descriptions repeat on every row, and each
   new measurement (humidity, wind) widens a table that has two meanings.
2. **Star schema (Kimball).** One fact table per kind of measurement, and
   small dimension tables for the descriptions. Facts point to dimensions.
3. **Data Vault.** Built for many sources and a long history of changes. Too
   heavy for two sources and five areas.

## Decision

A star schema, plus one wide mart that answers the question.

```mermaid
flowchart LR
    dr[dim_region] --- fd[fct_hourly_demand]
    dd[dim_date] --- fd
    dh[dim_hour] --- fd
    dr --- fw[fct_hourly_weather]
    dd --- fw
    dh --- fw
    fd --> m[mart_demand_vs_weather]
    fw --> m
```

- **Facts:** `fct_hourly_demand` (demand and forecast) and `fct_hourly_weather`
  (temperature, more variables later). One row per area per hour, in UTC.
  Weather is a fact, not a dimension, because it changes every hour.
- **Dimensions:** `dim_region` (a seed: name, city, coordinates, time zone),
  `dim_date` (generated from the dates in the facts) and `dim_hour` (the 24 hours).
- **Mart:** `mart_demand_vs_weather` joins the two facts on area and hour with
  a LEFT JOIN from demand. Charts and the dashboard read it.
- **Checks:** every fact row must point to an existing dimension row
  (`relationships` tests), and each table has one row per key.

## Consequences

- Adding a variable (humidity) means a column in `fct_hourly_weather`. The mart
  and the charts keep working.
- Adding an area means one line in `config.py` and one row in the `dim_region` seed.
  A test fails if the two disagree.
- Descriptions live in one place, and the dashboard can show local time from
  the time zone in `dim_region` while every stored time stays UTC.
- The cost: more tables than one wide table, and a join to read them. The mart
  exists so that readers rarely need to do that join themselves.
- `dim_hour` is in UTC, so "18:00" is evening in London and lunchtime in Los
  Angeles. A local-hour version is a later idea.
