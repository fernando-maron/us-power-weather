"""Tests for dashboard_data.py. Read the test names first: they say what it promises."""

from datetime import datetime, timedelta

import duckdb
import pandas as pd

from us_power_weather import dashboard_data as data

START = datetime(2026, 12, 1, 0, 0)


def hour(n):
    return START + timedelta(hours=n)


# ---- load_hours ----


def test_load_hours_returns_only_the_chosen_area(warehouse):
    hours = data.load_hours("PJM", warehouse=warehouse)

    assert len(hours) == 2


def test_load_hours_without_days_returns_every_hour_oldest_first(warehouse):
    hours = data.load_hours("CISO", warehouse=warehouse)

    assert len(hours) == 240
    assert hours["hour_utc"].is_monotonic_increasing


def test_load_hours_with_days_counts_back_from_the_newest_hour(warehouse):
    hours = data.load_hours("CISO", days=2, warehouse=warehouse)

    assert len(hours) == 48
    assert hours["hour_utc"].iloc[-1] == hour(239)


def test_load_hours_turns_zero_demand_into_an_empty_value(warehouse):
    con = duckdb.connect(str(warehouse))
    con.execute("UPDATE mart_demand_vs_weather SET demand_mwh = 0 WHERE area = 'PJM'")
    con.close()

    hours = data.load_hours("PJM", warehouse=warehouse)

    assert hours["demand_mwh"].isna().all()


# ---- demand_lines ----


def make_hours(demand, provisional, forecast=None):
    n = len(demand)
    return pd.DataFrame(
        {
            "hour_utc": [hour(i) for i in range(n)],
            "demand_mwh": demand,
            "forecast_mwh": forecast or [None] * n,
            "is_provisional": provisional,
            "temperature_c": [None] * n,
        }
    )


def line(lines, series):
    return lines[lines["series"] == series].set_index("hour_utc")["mwh"]


def test_demand_lines_split_final_and_provisional_demand():
    hours = make_hours([1.0, 2.0, 3.0], [False, False, True])

    lines = data.demand_lines(hours)

    assert line(lines, data.FINAL).dropna().tolist() == [1.0, 2.0]
    assert line(lines, data.PROVISIONAL).dropna().tolist() == [2.0, 3.0]  # starts early


def test_demand_lines_leave_a_hole_empty_instead_of_joining_across_it():
    hours = make_hours([1.0, 2.0, 3.0], [False, False, False])
    hours = hours.drop(index=1)  # hour 1 is missing

    lines = data.demand_lines(hours)

    final = line(lines, data.FINAL)
    assert len(final) == 3
    assert pd.isna(final[hour(1)])


def test_demand_lines_keep_the_forecast_as_its_own_line():
    hours = make_hours([1.0, 2.0], [False, False], forecast=[5.0, 6.0])

    lines = data.demand_lines(hours)

    assert line(lines, data.FORECAST).tolist() == [5.0, 6.0]


def test_demand_lines_daily_gives_one_average_per_day():
    hours = make_hours([10.0] * 24 + [20.0] * 24, [False] * 48)

    lines = data.demand_lines(hours, daily=True)

    assert line(lines, data.FINAL).tolist() == [10.0, 20.0]


# ---- temperature_dots ----


def test_temperature_dots_keep_only_hours_with_demand_and_temperature():
    hours = make_hours([1.0, None, 3.0], [False] * 3)
    hours["temperature_c"] = [10.0, 11.0, None]

    dots, _ = data.temperature_dots(hours)

    assert len(dots) == 1


def test_temperature_dots_show_a_random_sample_when_there_are_too_many():
    n = data.MAX_DOTS + 100
    hours = make_hours([1.0] * n, [False] * n)
    hours["temperature_c"] = [10.0] * n

    dots, bands = data.temperature_dots(hours)

    assert len(dots) == data.MAX_DOTS
    assert bands["hours"].sum() == n  # the averages still use every hour
