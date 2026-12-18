"""Tests for chart.py. Read the test names first: they say what it promises."""

from datetime import datetime, timedelta

import duckdb
import pytest

from us_power_weather import chart

START = datetime(2026, 12, 1, 0, 0)


def hour(n):
    return START + timedelta(hours=n)


# A row is (hour_utc, demand_mwh, forecast_mwh, is_provisional).
ROWS = [
    (hour(0), 100.0, 90.0, False),
    (hour(1), 110.0, 95.0, False),
    (hour(2), 120.0, 99.0, True),
    (hour(3), 130.0, 101.0, True),
    (hour(4), None, 105.0, None),  # forecast only, demand not there yet
]


def write_warehouse(path, rows=ROWS):
    con = duckdb.connect(str(path))
    con.execute(
        "CREATE TABLE fct_hourly_demand (area VARCHAR, hour_utc TIMESTAMP, "
        "demand_mwh DOUBLE, forecast_mwh DOUBLE, is_provisional BOOLEAN)"
    )
    for h, d, f, p in rows:
        con.execute(
            "INSERT INTO fct_hourly_demand VALUES ('CISO', ?, ?, ?, ?)", [h, d, f, p]
        )
    con.close()


def test_final_hours_are_separate_from_provisional_hours():
    final, provisional = chart.split_demand(ROWS)

    assert final == [(hour(0), 100.0), (hour(1), 110.0)]
    assert [h for h, _ in provisional][1:] == [hour(2), hour(3)]


def test_provisional_line_starts_where_the_final_line_ends():
    final, provisional = chart.split_demand(ROWS)

    assert provisional[0] == final[-1]


def test_hours_without_demand_are_left_out_of_the_demand_lines():
    final, provisional = chart.split_demand(ROWS)

    assert hour(4) not in [h for h, _ in final + provisional]


def test_scattered_final_hours_are_not_joined_to_far_away_provisional_hours():
    rows = [
        (hour(0), 100.0, None, False),  # final, but far from the provisional hours
        (hour(5), 120.0, None, True),
        (hour(6), 130.0, None, True),
    ]

    _, provisional = chart.split_demand(rows)

    assert provisional == [(hour(5), 120.0), (hour(6), 130.0)]


def test_a_hole_in_the_hours_breaks_the_line():
    points = [(hour(0), 1.0), (hour(1), 2.0), (hour(5), 3.0)]

    result = chart.with_gaps(points)

    assert len(result) == 4
    assert result[2][0] == hour(2)
    assert result[2][1] != result[2][1]  # NaN: the line stops here


def test_hours_with_no_hole_are_left_alone():
    points = [(hour(0), 1.0), (hour(1), 2.0), (hour(2), 3.0)]

    assert chart.with_gaps(points) == points


def test_all_provisional_data_draws_one_line_and_nothing_breaks():
    rows = [(hour(0), 100.0, 90.0, True), (hour(1), 110.0, 95.0, True)]

    final, provisional = chart.split_demand(rows)

    assert final == []
    assert provisional == [(hour(0), 100.0), (hour(1), 110.0)]


def test_load_rows_returns_one_area_oldest_hour_first(tmp_path):
    write_warehouse(tmp_path / "w.duckdb")

    rows = chart.load_rows("CISO", tmp_path / "w.duckdb")

    assert [r[0] for r in rows] == [hour(i) for i in range(5)]


def test_build_chart_writes_a_png_file(tmp_path):
    write_warehouse(tmp_path / "w.duckdb")

    path = chart.build_chart("CISO", tmp_path / "w.duckdb", tmp_path / "charts")

    assert path == tmp_path / "charts" / "demand_CISO.png"
    assert path.read_bytes().startswith(b"\x89PNG")


def test_unknown_area_is_refused(tmp_path):
    with pytest.raises(ValueError, match="Unknown area"):
        chart.build_chart("XXXX", tmp_path / "w.duckdb", tmp_path)


def test_area_with_no_rows_says_to_run_dbt(tmp_path):
    write_warehouse(tmp_path / "w.duckdb", rows=[])

    with pytest.raises(ValueError, match="make dbt"):
        chart.build_chart("CISO", tmp_path / "w.duckdb", tmp_path)


def test_a_few_days_get_one_date_label_per_day():
    assert chart.days_between_ticks(hour(0), hour(24 * 4)) == 1


def test_a_month_gets_a_label_every_few_days():
    assert chart.days_between_ticks(hour(0), hour(24 * 30)) == 4


def test_the_chart_keeps_only_the_last_days():
    rows = [
        (hour(24 * d), 100.0, 90.0, False) for d in range(10)
    ]  # one row a day, 10 days

    kept = chart.last_days(rows, 3)

    assert [r[0] for r in kept] == [hour(24 * 7), hour(24 * 8), hour(24 * 9)]


def test_an_empty_table_stays_empty_when_cutting_days():
    assert chart.last_days([], 7) == []
