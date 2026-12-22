"""Checks on the Airflow DAG files that do not need Airflow installed.

The DAGs run inside Docker, where our config.py is not imported, so the numbers
are written in the DAG files. These tests make sure they match config.py.
"""

from pathlib import Path

from us_power_weather import config

DAGS = Path("airflow/dags")


def test_weekly_dag_fetches_as_many_days_as_the_config_says():
    text = (DAGS / "weekly_backfill.py").read_text()

    assert f"DAYS = {config.WEEKLY_REFETCH_DAYS}" in text


def test_daily_dag_uses_the_default_window_so_the_config_decides_it():
    text = (DAGS / "daily_refresh.py").read_text()

    commands = [
        line
        for line in text.splitlines()
        if line.strip().startswith("bash_command") and "ingest" in line
    ]
    assert len(commands) == 1
    assert "--days" not in commands[0]  # no --days: ingest uses DAILY_REFETCH_DAYS
