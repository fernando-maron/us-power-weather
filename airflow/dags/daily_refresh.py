"""The daily DAG: fetch the last 4 days, then rebuild the warehouse.

    ingest  -->  dbt_build

  1. ingest: fetch EIA demand and Open-Meteo weather for the last
     DAILY_REFETCH_DAYS days and save them as new bronze files.
  2. dbt_build: rebuild staging, facts, dims and the mart, and run all the checks.

Why catchup=False: every run fetches the last 4 days, so a day Airflow missed
(PC off) is covered by the next run. Catch-up runs would repeat the same fetch.
For a longer gap, run by hand: python -m us_power_weather.ingest --days N
"""

from datetime import UTC, datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PYTHON = "/opt/venv/bin/python"
DBT = "/opt/venv/bin/dbt"

default_args = {
    "retries": 2,  # try again if a task fails ...
    "retry_delay": timedelta(minutes=10),  # ... after waiting 10 minutes
}

with DAG(
    dag_id="daily_refresh",
    # 12:00 UTC every day. EIA was fast in the afternoon and slow at night.
    schedule="0 12 * * *",
    start_date=datetime(2026, 12, 22, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,  # never two runs at once: DuckDB has one writer
    default_args=default_args,
    tags=["daily"],
) as dag:
    ingest = BashOperator(
        task_id="ingest",
        bash_command=f"{PYTHON} -m us_power_weather.ingest",
        cwd="/opt/pipeline",
    )
    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=f"{DBT} build --profiles-dir .",
        cwd="/opt/pipeline/dbt",
    )

    ingest >> dbt_build  # dbt only runs if ingest succeeded
