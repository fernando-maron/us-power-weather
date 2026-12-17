# us-power-weather

A batch data pipeline that asks one question: **how does weather drive
electricity demand in the United States?**

> **Status:** work in progress, round 1 of 6. Planned first showable version:
> 2027-01-08. The pipeline is built in small steps, each one working end to end.
> See [Where it stands](#where-it-stands) for what already runs.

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

## Where it stands

| Done (merged) | Next |
|---|---|
| Config for the 5 grid areas and the load settings | One dbt model (gold) and one chart (end of round 1) |
| HTTP client with retries that never logs the API key; call timings in the logs | Open-Meteo weather and the join (round 2) |
| EIA client with paging | dbt tests and CI on pull requests (round 3) |
| Bronze: every fetch saved as a raw JSON file | |
| Ingest script for all five areas | |
| Silver: one clean row per area, type and hour (DuckDB) | |
| `make explore`: a DuckDB web UI with a view per table | |
| CI on every pull request; `main` is protected | |

## How the data flows

```
EIA API  ──►  bronze (raw JSON, one file per fetch)  ──►  silver  ──►  gold (dbt)  ──►  chart
Open-Meteo (round 2) ──►  bronze  ──────────────────────────┘
```

Everything runs locally for now (files in `data/`, DuckDB as the engine). AWS
comes in round 5.

## Known limits of the data

These come from a 36-hour check of both APIs before any pipeline code was written:

- EIA revises about 5% of hours, only during the first two days. Recent hours
  are marked **provisional** and the daily run re-fetches the last 3 days.
- The Open-Meteo archive returns model-filled values, even for hours that
  have not happened yet. Those hours will be dropped when weather is added.
- Both APIs time out now and then, so every call retries with growing waits.
- All times are UTC. One row means one area in one hour.

## Development

Requires [uv](https://docs.astral.sh/uv/). Common commands:

```bash
uv sync                      # install the dependencies
uv run pre-commit install    # run the checks before every commit
make check                   # lint and test
```

Fetch demand for the last 3 days of all five areas into `data/bronze/`, build
silver from it, then look at the tables in your browser:

```bash
uv run python -m us_power_weather.ingest --days 3
uv run python -m us_power_weather.silver
make explore        # then open http://localhost:4213, press Enter to stop
```

Copy `.env.example` to `.env` and add your own free
[EIA API key](https://www.eia.gov/opendata/register.php). The `.env` file is
never committed.
