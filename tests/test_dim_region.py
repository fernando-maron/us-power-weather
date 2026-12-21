import csv
from pathlib import Path

from us_power_weather import config

SEED = Path("dbt/seeds/dim_region.csv")


def seed_rows():
    with SEED.open() as file:
        return {row["area"]: row for row in csv.DictReader(file)}


def test_the_seed_has_the_same_areas_as_config():
    assert set(seed_rows()) == {area.code for area in config.AREAS}


def test_the_seed_has_the_same_cities_and_coordinates_as_config():
    rows = seed_rows()
    for area in config.AREAS:
        row = rows[area.code]
        assert row["city"] == area.city
        assert float(row["latitude"]) == area.lat
        assert float(row["longitude"]) == area.lon


def test_dbt_provisional_days_matches_config():
    text = Path("dbt/dbt_project.yml").read_text()
    line = next(line for line in text.splitlines() if "provisional_days:" in line)
    number = int(line.split(":")[1].split("#")[0])
    assert number == config.PROVISIONAL_DAYS
