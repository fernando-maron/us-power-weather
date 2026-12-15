# us-power-weather

A batch data pipeline that asks one question: **how does weather drive
electricity demand in the United States?**

> **Status:** work in progress. Planned first showable version: 2027-01-08.
> The pipeline is being built in small steps, each one working end to end.

## The question and who it is for

Utilities forecast demand from the weather. This project collects hourly
electricity demand for five US grid areas, joins it with hourly temperature, and
produces clean tables that an energy analyst can explore in a dashboard and a
data scientist can use as a starting point for forecasts.

## Data sources and attribution

- **Electricity demand and day-ahead forecast:** hourly data from the
  [U.S. Energy Information Administration (EIA)](https://www.eia.gov/opendata/)
  API. The tables in this project are transformed from EIA data and are not EIA's
  own figures. This project is not endorsed by EIA.
- **Weather:** [Weather data by Open-Meteo.com](https://open-meteo.com/),
  licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
  data was transformed for this project.

## Plan

Built in rounds, each one working end to end:

1. Skeleton: EIA only, running locally (Python, DuckDB, one dbt model)
2. Add weather and join it with demand
3. dbt tests and CI on pull requests
4. Airflow: a daily run with retries and catch-up
5. AWS with Terraform, and Athena as a second target
6. Dashboard and documentation polish

After that: PySpark for larger data, European data and prices, a second cloud.

## Development

Requires [uv](https://docs.astral.sh/uv/). Common commands:

```bash
uv sync                      # install the dependencies
uv run pre-commit install    # run the checks before every commit
make check                   # lint and test
```

Copy `.env.example` to `.env` and add your own free
[EIA API key](https://www.eia.gov/opendata/register.php). The `.env` file is
never committed.
