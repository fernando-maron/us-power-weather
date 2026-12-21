"""Tests for chart_weather.py. Read the test names first: they say what it promises."""

from datetime import datetime, timedelta

import duckdb
import pytest

from us_power_weather import chart_weather

START = datetime(2026, 12, 1, 0, 0)


def hour(n):
    return START + timedelta(hours=n)


def write_warehouse(path, rows):
    """rows are (area, hour_utc, demand_mwh, temperature_c)."""
    con = duckdb.connect(str(path))
    con.execute(
        "CREATE TABLE mart_demand_vs_weather (area VARCHAR, hour_utc TIMESTAMP, "
        "demand_mwh DOUBLE, forecast_mwh DOUBLE, is_provisional BOOLEAN, temperature_c DOUBLE)"
    )
    for area, h, demand, temp in rows:
        con.execute(
            "INSERT INTO mart_demand_vs_weather VALUES (?, ?, ?, NULL, NULL, ?)",
            [area, h, demand, temp],
        )
    con.close()


def test_hours_are_grouped_into_two_degree_bands():
    points = [(10.0, 100.0), (11.9, 120.0), (12.0, 200.0)] * 5  # 5 hours in each band

    result = chart_weather.average_by_band(points, width=2.0, min_hours=5)

    assert [(x, y) for x, y, _ in result] == [(11.0, 110.0), (13.0, 200.0)]


def test_each_band_reports_how_many_hours_it_holds():
    points = [(10.0, 100.0)] * 7

    result = chart_weather.average_by_band(points, width=2.0, min_hours=5)

    assert result == [(11.0, 100.0, 7)]


def test_a_band_with_few_hours_is_left_out():
    points = [(10.0, 100.0)] * 5 + [(30.0, 999.0)] * 2

    result = chart_weather.average_by_band(points, width=2.0, min_hours=5)

    assert [x for x, _, _ in result] == [11.0]


def test_bands_come_out_coldest_first():
    points = [(20.0, 1.0)] * 5 + [(-4.0, 1.0)] * 5 + [(8.0, 1.0)] * 5

    result = chart_weather.average_by_band(points, width=2.0, min_hours=5)

    assert [x for x, _, _ in result] == [-3.0, 9.0, 21.0]


def test_below_zero_goes_into_the_right_band():
    points = [(-0.5, 10.0)] * 5  # -0.5 belongs to the band -2 to 0, whose middle is -1

    result = chart_weather.average_by_band(points, width=2.0, min_hours=5)

    assert result == [(-1.0, 10.0, 5)]


def test_load_rows_skips_hours_without_demand_or_temperature(tmp_path):
    write_warehouse(
        tmp_path / "w.duckdb",
        [
            ("CISO", hour(0), 100.0, 10.0),
            ("CISO", hour(1), None, 11.0),  # no demand yet
            ("CISO", hour(2), 120.0, None),  # no temperature
            ("NYIS", hour(0), 999.0, 1.0),  # another area
        ],
    )

    rows = chart_weather.load_rows("CISO", tmp_path / "w.duckdb")

    assert rows == [(hour(0), 100.0, 10.0)]


def test_build_chart_writes_a_png_file(tmp_path):
    write_warehouse(
        tmp_path / "w.duckdb",
        [("CISO", hour(i), 100.0 + i, 10.0 + i % 5) for i in range(30)],
    )

    path = chart_weather.build_chart("CISO", tmp_path / "w.duckdb", tmp_path / "charts")

    assert path == tmp_path / "charts" / "demand_vs_temperature_CISO.png"
    assert path.read_bytes().startswith(b"\x89PNG")


def test_unknown_area_is_refused(tmp_path):
    with pytest.raises(ValueError, match="Unknown area"):
        chart_weather.build_chart("XXXX", tmp_path / "w.duckdb", tmp_path)


def test_no_hours_says_to_run_dbt(tmp_path):
    write_warehouse(tmp_path / "w.duckdb", [])

    with pytest.raises(ValueError, match="make dbt"):
        chart_weather.build_chart("CISO", tmp_path / "w.duckdb", tmp_path)
