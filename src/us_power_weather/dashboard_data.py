"""The data behind the dashboard: read the gold mart and shape it for the charts.

No Streamlit in this file, so the tests can run it without a web page.
Everything comes from mart_demand_vs_weather, built by `make dbt`.
"""

from datetime import timedelta
from pathlib import Path

import duckdb
import pandas as pd

from us_power_weather.chart_weather import average_by_band

WAREHOUSE = Path("data/warehouse.duckdb")

# Above this many days the demand chart shows one point per day, not per hour:
# three years of hours would be 26,000 points per line, too many to draw.
DAILY_ABOVE_DAYS = 90

# The scatter shows at most this many dots (a random sample). The band
# averages still use every hour.
MAX_DOTS = 5000

PROVISIONAL = "Demand (provisional, EIA may still revise it)"
FINAL = "Demand (final)"
FORECAST = "EIA day-ahead forecast"


def load_hours(area, days=None, warehouse=WAREHOUSE):
    """The hours of one area, oldest first, as a table with these columns:

    hour_utc, demand_mwh, forecast_mwh, is_provisional, temperature_c

    days=None means every hour. Otherwise only the last `days` days, counted
    back from the newest hour that has demand. Demand of 0 or less is turned
    into an empty value: EIA reports exact zeros when its data feed is down.
    """
    con = duckdb.connect(str(warehouse), read_only=True)
    try:
        cutoff = None
        if days is not None:
            newest = con.execute(
                "SELECT max(hour_utc) FROM mart_demand_vs_weather "
                "WHERE area = ? AND demand_mwh IS NOT NULL",
                [area],
            ).fetchall()[0][0]
            if newest is not None:
                cutoff = newest - timedelta(days=days)

        sql = (
            "SELECT hour_utc, "
            "CASE WHEN demand_mwh > 0 THEN demand_mwh END AS demand_mwh, "
            "forecast_mwh, is_provisional, temperature_c "
            "FROM mart_demand_vs_weather WHERE area = ?"
        )
        parameters = [area]
        if cutoff is not None:
            sql += " AND hour_utc > ?"
            parameters.append(cutoff)
        return con.execute(sql + " ORDER BY hour_utc", parameters).df()
    finally:
        con.close()


def demand_lines(hours, daily=False):
    """Three lines for the time chart, as a long table: hour_utc, series, mwh.

    - final demand and provisional demand are two lines, so the chart can draw
      the provisional one dashed
    - the provisional line also starts one hour early, so the two lines touch
    - missing hours stay empty, so a line breaks at a hole instead of crossing it
    daily=True averages each day into one point.
    """
    provisional = hours["is_provisional"].eq(True)
    final = hours["demand_mwh"].notna() & ~provisional
    touches = final & provisional.shift(-1, fill_value=False)

    wide = pd.DataFrame(
        {
            FINAL: hours["demand_mwh"].where(final),
            PROVISIONAL: hours["demand_mwh"].where(provisional | touches),
            FORECAST: hours["forecast_mwh"],
        }
    )
    wide.index = hours["hour_utc"]

    if daily:
        wide = wide.resample("D").mean()
    else:
        wide = wide.asfreq("h")  # one row per hour, empty where an hour is missing
    return wide.reset_index().melt(
        id_vars="hour_utc", var_name="series", value_name="mwh"
    )


def temperature_dots(hours):
    """The hours that have both demand and temperature, for the scatter chart.

    Returns (dots, bands). dots is a table (at most MAX_DOTS random hours) and
    bands is the average demand in each 2-degree temperature band, from every hour.
    """
    both = hours.dropna(subset=["demand_mwh", "temperature_c"])

    points = list(zip(both["temperature_c"], both["demand_mwh"], strict=True))
    bands = pd.DataFrame(
        average_by_band(points),
        columns=["temperature_c", "demand_mwh", "hours"],
    )

    dots = both if len(both) <= MAX_DOTS else both.sample(MAX_DOTS, random_state=0)
    return dots[["hour_utc", "temperature_c", "demand_mwh"]], bands
