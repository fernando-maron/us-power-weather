# 2. dbt staging replaces the Python silver step

Status: accepted (2026-12-22), done in round 3.

## Context

Rounds 1 and 2 cleaned the raw JSON (bronze) in a Python module, `silver.py`:
DuckDB SQL that kept the latest fetch of each hour, turned text into numbers and
wrote Parquet files. dbt then read those files. The two steps overlapped: the
cleaning SQL is what dbt calls a staging model. It also meant two commands to
run and two places to read the logic.

## Options

1. **Keep `silver.py`.** Nothing to change, but the logic stays outside dbt, so
   dbt cannot test it or show it in its lineage.
2. **Move the SQL into dbt staging models** that read the bronze files directly
   through a dbt source, and delete `silver.py`.

## Decision

Option 2: `stg_eia_demand` and `stg_weather_hourly` hold the same SQL.

It was done in two steps, so nothing was lost:

1. The staging models were added next to `silver.py` and compared with it on the
   real data: 0 rows differed. The comparison found a real bug, a time-zone
   setting that dbt lacked and `silver.py` had. dbt now sets `TimeZone: UTC`.
2. The 14 tests of `silver.py` were ported to `tests/test_staging.py`, then the
   fact models were pointed at staging and `silver.py` was deleted. The gold
   tables came out identical (4,205 rows each, 0 differences).

## Consequences

- The daily flow is `ingest`, then `make dbt`.
- The whole path after bronze is visible in dbt's lineage graph (`make dbt-docs`)
  and covered by its tests, and CI runs it on fake data.
- Bronze is the only layer outside dbt. In medallion words, staging is silver.
- The cost: one dbt run takes a few seconds, so the staging tests run dbt once on a
  folder with every scenario, instead of once per test.
- Later, in AWS (round 5), the same models should run on Athena. Reading JSON
  from S3 may need a small change to the source definition, which is now the
  only place that knows where bronze lives.
