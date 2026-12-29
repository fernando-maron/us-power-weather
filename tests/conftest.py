"""Shared test helpers (pytest finds this file by itself)."""

from datetime import datetime, timedelta

import duckdb
import pytest

START = datetime(2026, 12, 1, 0, 0)


def hour(n):
    return START + timedelta(hours=n)


@pytest.fixture
def warehouse(tmp_path):
    """A tiny warehouse with a mart table: CISO has 10 days of hours, PJM has 2."""
    path = tmp_path / "warehouse.duckdb"
    con = duckdb.connect(str(path))
    con.execute(
        "CREATE TABLE mart_demand_vs_weather (area VARCHAR, hour_utc TIMESTAMP, "
        "demand_mwh DOUBLE, forecast_mwh DOUBLE, is_provisional BOOLEAN, temperature_c DOUBLE)"
    )
    for n in range(24 * 10):
        con.execute(
            "INSERT INTO mart_demand_vs_weather VALUES ('CISO', ?, ?, ?, ?, ?)",
            [hour(n), 1000.0 + n, 900.0 + n, n >= 24 * 10 - 5, 10.0 + n / 100],
        )
    for n in range(2):
        con.execute(
            "INSERT INTO mart_demand_vs_weather VALUES ('PJM', ?, 5000.0, 4900.0, FALSE, 5.0)",
            [hour(n)],
        )
    con.close()
    return path
