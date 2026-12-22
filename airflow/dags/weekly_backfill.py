"""The weekly DAG: re-fetch the last 30 days, then rebuild the warehouse.

    ingest_30_days  -->  dbt_build

A safety net for the daily DAG, which only looks at the last 4 days. If the PC
was off for a week, or EIA revised an older hour, this run fixes it. Same two
tasks as daily_refresh, only the window is bigger.

Safe to repeat: bronze only grows, and staging keeps the latest fetch of each
hour, so a second run gives the same gold tables (tests/test_idempotent.py).
"""

from datetime import UTC, datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PYTHON = "/opt/venv/bin/python"
DBT = "/opt/venv/bin/dbt"
DAYS = 30  # must equal WEEKLY_REFETCH_DAYS in config.py (tests/test_dags.py checks it)

default_args = {
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
}

with DAG(
    dag_id="weekly_backfill",
    # Sundays 15:00 UTC. The daily DAG runs at 12:00, so the two never overlap
    # (DuckDB has one writer).
    schedule="0 15 * * 0",
    start_date=datetime(2026, 12, 22, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["weekly"],
) as dag:
    ingest = BashOperator(
        task_id="ingest_30_days",
        bash_command=f"{PYTHON} -m us_power_weather.ingest --days {DAYS}",
        cwd="/opt/pipeline",
    )
    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=f"{DBT} build --profiles-dir .",
        cwd="/opt/pipeline/dbt",
    )

    ingest >> dbt_build
