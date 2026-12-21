import duckdb

from us_power_weather.ci_data import AREA_CODES, HOURS, build_ci_data


def count(silver_dir, name):
    path = silver_dir / f"{name}.parquet"
    return duckdb.sql(f"SELECT count(*) FROM read_parquet('{path}')").fetchall()[0][0]


def test_fake_data_has_demand_and_forecast_for_every_hour(tmp_path):
    silver_dir = build_ci_data(tmp_path)
    assert count(silver_dir, "eia_demand") == len(AREA_CODES) * HOURS * 2


def test_fake_data_has_one_temperature_per_area_and_hour(tmp_path):
    silver_dir = build_ci_data(tmp_path)
    assert count(silver_dir, "weather_hourly") == len(AREA_CODES) * HOURS


def test_fake_data_stays_inside_the_folder_it_is_given(tmp_path):
    build_ci_data(tmp_path)
    assert (tmp_path / "bronze" / "eia" / "CISO").is_dir()
    assert (tmp_path / "silver" / "eia_demand.parquet").exists()
