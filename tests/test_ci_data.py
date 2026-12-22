import json

from us_power_weather.ci_data import AREA_CODES, HOURS, build_ci_data


def read_files(bronze_dir, source):
    """The content of every bronze file of one source."""
    return [
        json.loads(f.read_text()) for f in sorted(bronze_dir.glob(f"{source}/*/*.json"))
    ]


def test_fake_demand_has_demand_and_forecast_for_every_hour(tmp_path):
    bronze_dir = build_ci_data(tmp_path)

    files = read_files(bronze_dir, "eia")

    assert len(files) == len(AREA_CODES)
    assert all(len(f["rows"]) == HOURS * 2 for f in files)


def test_fake_weather_has_one_temperature_per_hour(tmp_path):
    bronze_dir = build_ci_data(tmp_path)

    files = read_files(bronze_dir, "open-meteo")

    assert len(files) == len(AREA_CODES)
    assert all(len(f["response"]["hourly"]["time"]) == HOURS for f in files)
    assert all(len(f["response"]["hourly"]["temperature_2m"]) == HOURS for f in files)


def test_fake_data_stays_inside_the_folder_it_is_given(tmp_path):
    build_ci_data(tmp_path)

    assert (tmp_path / "bronze" / "eia" / "CISO").is_dir()
    assert not (tmp_path / "silver").exists()
