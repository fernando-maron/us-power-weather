"""Run the dashboard page without a browser (Streamlit's AppTest) and check it works.

Read the test names first: they say what a person can do in the page.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

# The page, found from this test file, so the tests work from any folder.
PAGE = str(Path(__file__).parent.parent / "src/us_power_weather/dashboard.py")


@pytest.fixture
def app(warehouse, monkeypatch):
    """The page, pointed at the tiny warehouse from conftest.py."""
    monkeypatch.setenv("DASHBOARD_WAREHOUSE", str(warehouse))
    return AppTest.from_file(PAGE, default_timeout=30)


def test_the_page_opens_without_errors(app):
    app.run()

    assert not app.exception
    assert app.title[0].value.startswith("How does weather drive")


def test_the_page_shows_two_charts_and_three_numbers(app):
    app.run()

    assert len(app.metric) == 3
    assert [s.value for s in app.subheader][1] == "Demand against temperature"


def test_picking_another_area_changes_the_chart_title(app):
    app.run()

    app.sidebar.selectbox[0].select_index(4).run()  # PJM, the last area in config

    assert not app.exception
    assert "PJM" in app.subheader[0].value


def test_every_period_can_be_picked(app):
    app.run()

    for label in app.sidebar.selectbox[1].options:
        app.sidebar.selectbox[1].select(label).run()
        assert not app.exception


def test_without_a_warehouse_the_page_says_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setenv("DASHBOARD_WAREHOUSE", str(tmp_path / "nothing.duckdb"))

    app = AppTest.from_file(PAGE, default_timeout=30).run()

    assert "make refresh" in app.error[0].value
