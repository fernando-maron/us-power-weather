# us-power-weather

A batch data pipeline that asks one question: **how does weather drive
electricity demand in the United States?**

> **Status:** work in progress. Rounds 1 to 5 of 6 are done (EIA demand and
> Open-Meteo weather, joined, with charts; a dbt star schema with tests, run in CI;
> a daily Airflow run in Docker; the raw data in S3, queryable with Athena). Round 6
> has its first version: a Streamlit dashboard. The final polish is left.
> Planned first showable version: 2027-01-08. The pipeline is built in small
> steps, each one working end to end. See [Where it stands](#where-it-stands)
> for what already runs.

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

1. Skeleton: EIA only, running locally (Python, DuckDB, one dbt model) **(done)**
2. Add weather and join it with demand **(done)**
3. dbt star schema, tests, and dbt running in CI on pull requests **(done)**
4. Airflow in Docker: a daily run with retries, and a weekly 30-day safety net **(done)**
5. AWS with Terraform, and Athena as a second target **(done)**
6. Dashboard and documentation polish **(first version of the dashboard done)**

After that: PySpark for larger data, European data and prices, a second cloud.

## Where it stands

Rounds 1 to 5 work end to end on real EIA and Open-Meteo data.

**Demand over time (California).** Dashed where EIA may still revise the value:

![Hourly electricity demand in California (CISO): demand as a blue line, dashed where EIA may still revise it, and EIA's day-ahead forecast in orange](docs/images/demand_CISO.png)

**Demand against temperature (Philadelphia area, PJM).** Colder hours use more electricity (heating):

![Hourly demand against air temperature in the PJM area for the last 30 days: demand is highest at the coldest temperatures and falls as it warms up](docs/images/demand_vs_temperature_PJM.png)

Both charts show hourly values, so the time of day moves demand and temperature
together. They show that the two move together, not that one causes the other.

| Done (merged) | Next |
|---|---|
| Config for the 5 grid areas and the load settings | Final README polish and screenshots (round 6) |
| HTTP client with retries that never logs the API key; call timings in the logs | A public link for the dashboard (optional) |
| EIA client with paging; Open-Meteo client | A temperature unit toggle (Celsius or Fahrenheit) |
| Bronze: every fetch saved as a raw JSON file (EIA and weather) | |
| One `ingest` command for both sources, one area failing never stops the others | |
| Staging (silver) in dbt: clean rows for demand (one per area, type, hour) and weather (one per area, hour), read straight from the bronze files. It replaced a Python step with the same rows on the real data, and the old tests were ported | |
| Gold (dbt): two facts, three dimensions (`dim_region`, `dim_date`, `dim_hour`) and the join `mart_demand_vs_weather`, with 42 checks | |
| dbt runs in CI on every pull request, on tiny fake data (`make dbt-ci`), so a broken model cannot be merged | |
| `make explore` (a DuckDB web UI over every layer), `make chart`, `make chart-weather` | |
| Streamlit dashboard (round 6): pick an area and a period, see demand over time (provisional hours dashed) and demand against temperature, with a notes box on the data's limits; tested without a browser | |
| History back to 2024-01-01 (three years, 26,089 hours for each of the five areas), one `ingest --days 1087` run |
| AWS (round 5): Terraform builds a private S3 bucket with bronze (145 files, 65 MB), a Glue database and an Athena workgroup; two Athena tables read the raw JSON |
| Airflow in Docker (round 4): a daily DAG (fetch 4 days, then dbt) and a weekly one (30 days), with retries; reruns leave the gold tables identical (tested) | |
| CI on every pull request; `main` is protected | |

## How the data flows

```
EIA API    ──►  bronze/eia         ──►  stg_eia_demand     ──►  fct_hourly_demand ──┐
                                                                                    ├──►  mart_demand_vs_weather  ──►  charts
Open-Meteo ──►  bronze/open-meteo  ──►  stg_weather_hourly ──►  fct_hourly_weather ─┘

dim_region, dim_date, dim_hour: the facts point to them, and dbt tests check it.
```

dbt does everything after bronze. The staging models (`stg_eia_demand`,
`stg_weather_hourly`) read the raw JSON files, keep the latest fetch of each hour
and give the columns proper types. They are the silver layer in medallion words.

Every gold table has one row per area per hour (UTC). `fct_hourly_demand` holds
actual demand and EIA's day-ahead forecast side by side; hours that only have a
forecast stay in. `fct_hourly_weather` holds the air temperature in degrees
Celsius. The mart joins them on area and hour, and dbt tests prove that the
join keeps one row per area-hour and that every hour with demand has a
temperature. Gaps in the sources stay empty: nothing is filled in.

Everything runs locally (files in `data/`, DuckDB as the engine). A copy of
bronze also sits in S3 and can be queried with Athena (see the next section).

## The dashboard

```bash
make dashboard      # then open http://localhost:8501 (Ctrl+C to stop)
```

One page, two choices in the sidebar (a grid area and a period) and two charts:

- **Demand over time:** final demand (solid), demand EIA may still revise (dashed) and EIA's
  day-ahead forecast (orange). Hover for values, drag and scroll to zoom. Long periods show
  daily averages, so three years stays readable.
- **Demand against temperature:** one dot per hour and the average demand in each 2-degree
  band. It shows that the two move together, not that one causes the other.

It reads the DuckDB warehouse on the PC (built by `make dbt`) and leaves hours where EIA
reported 0 MWh out. `dashboard_data.py` holds the data functions and `dashboard.py` the page;
both are tested, the page with Streamlit's `AppTest`, which runs it without a browser.

## How it runs: Airflow in Docker

```
daily_refresh    every day 12:00 UTC      ingest (last 4 days)  ──►  dbt build
weekly_backfill  Sundays 15:00 UTC        ingest (last 30 days) ──►  dbt build
```

```bash
make airflow-env    # once: makes airflow/.env with random secrets (git-ignored)
make airflow-up     # builds the image, starts 4 containers (about 1.1 GB of memory)
# open http://localhost:8080 (user airflow, password airflow; reachable from your PC only)
# new DAGs start paused: flip the toggle on daily_refresh to schedule it
make airflow-down   # stop; the run history is kept
```

Tasks run inside the container, in their own virtualenv, on the same `src/`,
`dbt/` and `data/` folders as the PC. A task fails loudly if any area fails or
any of the 42 dbt checks fails, and Airflow retries it twice. Both DAGs are safe
to run again: a test runs dbt twice and re-fetches the same hours, and the gold
tables must stay identical. A missed day needs no catch-up, because the next
run fetches 4 days again (see decision 3).

## AWS: S3 and Athena, built with Terraform (round 5)

```
data/bronze/*.json ──make s3-sync──► S3 bucket (bronze/eia, bronze/open-meteo)
                                          ▲
                     Glue tables bronze_eia, bronze_open_meteo (they only describe the files)
                                          ▲
                     Athena workgroup (your SQL; results go to a second bucket for 7 days)
```

The raw JSON files are copied to S3 as they are, and Athena runs SQL on them where
they sit. Staging and gold (the dbt models) stay in DuckDB on the PC: running them on
Athena is not done (see decision 4).

- **Terraform** (`terraform/`) builds everything in AWS: a private, encrypted bronze
  bucket, a results bucket whose files are deleted after 7 days, a Glue database and an
  Athena workgroup that cancels any query scanning more than 1 GB. Every resource is
  tagged `project = us-power-weather`. `terraform destroy` removes it all.
- **Athena** (`athena/`): `create_tables.sql` makes two tables over the JSON, and
  `first_queries.sql` holds the first queries. Each bronze file is one line of JSON, so
  Athena reads it as one record and the files needed no change. The counts per area
  match the local files.

```bash
cd terraform
terraform plan       # show what would change (changes nothing)
terraform apply      # create it (by hand, after reading the plan)
terraform destroy    # delete everything the file created
cd .. && make s3-sync                    # copy new bronze files to S3 (adds files, never deletes)
make s3-sync ARGS=--dryrun               # show what would be copied
```

The project runs as a limited IAM user (S3, Athena and Glue). Its access key lives in
`~/.aws/credentials` on my PC, outside the repo, and is never stored in GitHub. The
account's organization denies actions in `us-east-1`, so everything is in `us-east-2`.
The Terraform state is local and git-ignored.

## Design decisions

Short records of the choices that shape the project, with the options considered:

- [1. A star schema, plus one wide mart for the question](docs/adr/0001-star-schema-plus-one-wide-mart.md)
- [2. dbt staging replaces the Python silver step](docs/adr/0002-dbt-staging-replaces-the-python-silver-step.md)
- [3. Airflow in Docker, LocalExecutor, a 4-day window instead of catch-up](docs/adr/0003-airflow-in-docker-with-a-four-day-window.md)
- [4. S3 and Athena on the raw JSON, built with Terraform, applied by hand](docs/adr/0004-s3-and-athena-on-the-raw-json-built-with-terraform.md)

`make dbt-docs` builds dbt's documentation site (every table, column and test, plus
the lineage graph) and serves it at http://localhost:8081 (Airflow keeps 8080, so both can run together).

## How it is checked

- Every change goes through a pull request. `main` is protected: a pull request
  and a passing CI check are required, for everyone.
- CI runs ruff (lint and format), pytest (102 tests, none of them calls an API),
  dbt on tiny fake data (42 checks: one row per key, no gaps in the join, every
  fact row has its dimension rows) and a secret scan over the whole git history.
- Pre-commit hooks run ruff and the secret scan before each commit.
- The API key lives only in a git-ignored `.env` file and never appears in logs.

## Known limits of the data

These come from a 36-hour check of both APIs before any pipeline code was written:

- EIA revises about 5% of hours, only during the first two days. Recent hours
  are marked **provisional** and the daily run re-fetches the last 4 days.
- The Open-Meteo archive returns model-filled values, even for hours that
  have not happened yet. Staging drops every weather hour that had not started
  when we fetched it.
- One city stands for each grid area (for example Philadelphia for PJM), which
  is a simplification: an area is much bigger than one city. Only the air
  temperature is used so far.
- The history starts on 2024-01-01 (UTC): three years, 26,089 hours per area
  (about 65 MB of raw JSON in bronze). It came from one `ingest --days 1087`
  run, about two and a half minutes for both sources. The older hours were
  fetched once, long after they happened, so they are final, not provisional.
- EIA has holes and bad values, and we do not fix them: FPL is missing 49 hours,
  PJM 22, and NYIS reports exactly 0 MWh for 11 hours (grid-data outages, for
  example 2026-02-10, hours 00 to 05). Charts and averages should leave
  those hours out.
- An hour stays provisional until we fetch it again at least 3 days after it
  happened. That is why the daily run looks back 4 days (one more than the
  provisional window): each hour is fetched once more after it turns 3 days old
  and becomes final. Hours fetched only once stay provisional, which is why the
  newest days in the chart are dashed. If a day is skipped, the hours of that
  gap stay provisional until a run that re-fetches 30 days (the weekly DAG, or
  `ingest --days 30` by hand).
- The dashboard reads the local warehouse, so it is not hosted anywhere: you run it with
  `make dashboard`.
- The S3 copy of bronze is as fresh as the last `make s3-sync`: the Airflow runs do not
  sync, because that would put the AWS key inside a container. Athena only sees the raw
  files, not the cleaned tables.
- The AWS login uses broad managed policies (S3, Athena, Glue). A custom policy limited to
  this project is still to do.
- Airflow runs on a PC, so the schedule only works while the PC and Docker are
  on. A missed day is covered by the next run. Hosting it on an always-on
  machine is not done yet.
- Both APIs time out now and then, so every call retries with growing waits.
- All times are UTC. One row means one area in one hour.

## Project layout

```
src/us_power_weather/   the Python pipeline: config, http (retries), eia, weather,
                        bronze, ingest, plus the dashboard, the charts and the explorer
dbt/                    staging models, marts (facts, dimensions, the join), seeds, tests
terraform/              S3 buckets, Glue database and Athena workgroup (round 5)
athena/                 the table definitions and first queries for Athena
airflow/                Dockerfile, compose file and the DAGs (daily, weekly, an environment check)
tests/                  one test file per code file
docs/adr/               decision records
```

## Development

Requires [uv](https://docs.astral.sh/uv/). Common commands:

```bash
uv sync                      # install the dependencies
uv run pre-commit install    # run the checks before every commit
make check                   # lint and test
```

Fetch demand and weather for the last 4 days (the daily load) of all five areas
into `data/bronze/`, build staging and gold with dbt, then look at the tables and the charts:

```bash
uv run python -m us_power_weather.ingest   # the only step that calls the APIs (EIA and Open-Meteo)
make dbt                                   # bronze -> staging -> gold, with tests (42 checks)
make dbt-ci                                # the same on tiny fake data in data/ci, as CI does
make dbt-docs                              # dbt's documentation site and lineage graph
make chart AREA=CISO                       # demand over time, PNG in data/charts/
make chart-weather AREA=PJM                # demand against temperature
make dashboard      # the Streamlit dashboard: http://localhost:8501, Ctrl+C to stop
make explore        # then open http://localhost:4213, press Enter to stop
```

To do all of it in one go (fetch, dbt, both charts): `make refresh`.

Stop `make explore` before running `make dbt` or `make refresh`: DuckDB lets only one program write
to its file at a time.

Copy `.env.example` to `.env` and add your own free
[EIA API key](https://www.eia.gov/opendata/register.php). The `.env` file is
never committed.
