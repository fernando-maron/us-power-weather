"""Draw one chart: how hourly demand moves with temperature, for one area.

Reads mart_demand_vs_weather (built by `make dbt`) and writes a PNG:
  - light dots: every hour, temperature on the x axis, demand on the y axis
  - dark line: the average demand in each 2-degree temperature band

The line makes the shape visible: demand is usually lowest at mild
temperatures and rises when it gets colder (heating) or hotter (cooling).

Careful: this is a picture of two things moving together, not a proof that
temperature causes the change. Time of day moves both of them too.

Run it from the project folder:
    make chart-weather AREA=CISO
"""

import argparse
import logging
import math

import duckdb
import matplotlib

matplotlib.use("Agg")  # draw to a file, not to a window
import matplotlib.pyplot as plt
import matplotlib.ticker

from us_power_weather import config
from us_power_weather.chart import (
    BLUE,
    CHART_DIR,
    TEXT,
    TEXT_LIGHT,
    WAREHOUSE,
    last_days,
)

DARK_BLUE = "#0b4a96"
BAND_WIDTH = 2.0  # degrees Celsius per band
MIN_HOURS_PER_BAND = 5  # a band with fewer hours is too noisy to draw
WEATHER_CHART_DAYS = 30  # more hours than the time chart, so the shape shows

log = logging.getLogger(__name__)


def load_rows(area, warehouse=WAREHOUSE):
    """Read the hours of one area that have BOTH demand and temperature.

    Each row is (hour_utc, demand_mwh, temperature_c), oldest hour first.
    """
    con = duckdb.connect(str(warehouse), read_only=True)
    rows = con.execute(
        "SELECT hour_utc, demand_mwh, temperature_c FROM mart_demand_vs_weather "
        "WHERE area = ? AND demand_mwh IS NOT NULL AND temperature_c IS NOT NULL "
        "ORDER BY hour_utc",
        [area],
    ).fetchall()
    con.close()
    return rows


def average_by_band(points, width=BAND_WIDTH, min_hours=MIN_HOURS_PER_BAND):
    """Average the demand inside each temperature band.

    points is a list of (temperature, demand). A band 10 to 12 degrees holds
    every hour from 10.0 up to (not including) 12.0. Returns a list of
    (middle of the band, average demand, number of hours), coldest first.
    Bands with fewer than min_hours hours are left out.
    """
    bands = {}
    for temperature, demand in points:
        start = math.floor(temperature / width) * width
        bands.setdefault(start, []).append(demand)
    return [
        (start + width / 2, sum(values) / len(values), len(values))
        for start, values in sorted(bands.items())
        if len(values) >= min_hours
    ]


def draw(area, rows, out_dir=CHART_DIR):
    """Draw the chart for one area and return the path of the PNG."""
    city = next(a.city for a in config.AREAS if a.code == area)
    points = [(temperature, demand) for _, demand, temperature in rows]
    line = average_by_band(points)

    fig, ax = plt.subplots(figsize=(10, 4.8), dpi=150)
    ax.scatter(
        [t for t, _ in points],
        [d for _, d in points],
        s=9,
        color=BLUE,
        alpha=0.35,
        linewidths=0,
        label="One hour",
    )
    if line:
        ax.plot(
            [x for x, _, _ in line],
            [y for _, y, _ in line],
            color=DARK_BLUE,
            linewidth=2.4,
            marker="o",
            markersize=4,
            label=f"Average demand per {BAND_WIDTH:g} °C band",
        )

    days = (rows[-1][0] - rows[0][0]).days + 1
    ax.set_title(
        f"{area} ({city}): demand against temperature, last {days} days",
        loc="left",
        color=TEXT,
    )
    ax.set_xlabel("Air temperature (°C)", color=TEXT_LIGHT)
    ax.set_ylabel("Demand, MWh per hour", color=TEXT_LIGHT)
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=TEXT_LIGHT)
    ax.legend(
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=2,
        labelcolor=TEXT,
        fontsize=9,
    )
    fig.text(
        0.01,
        0.01,
        "Sources: U.S. Energy Information Administration (EIA); "
        "weather data by Open-Meteo.com (CC BY 4.0). Hourly values, times in UTC.",
        color=TEXT_LIGHT,
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"demand_vs_temperature_{area}.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def build_chart(area, warehouse=WAREHOUSE, out_dir=CHART_DIR, days=WEATHER_CHART_DAYS):
    """Load one area from the mart and draw its last `days` days.

    Raises ValueError for an unknown area or when there are no hours to draw.
    """
    codes = [a.code for a in config.AREAS]
    if area not in codes:
        raise ValueError(f"Unknown area {area!r}. Choose one of: {', '.join(codes)}")
    rows = last_days(load_rows(area, warehouse), days)
    if not rows:
        raise ValueError(
            f"No hours with demand and temperature for {area}. Run make dbt first."
        )
    return draw(area, rows, out_dir)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description="Draw demand against temperature for one area."
    )
    parser.add_argument("--area", default="CISO", help="area code, e.g. CISO")
    parser.add_argument(
        "--days",
        type=int,
        default=WEATHER_CHART_DAYS,
        help="days to use (default: %(default)s)",
    )
    args = parser.parse_args()
    path = build_chart(args.area, days=args.days)
    log.info("chart written to %s", path)


if __name__ == "__main__":
    main()
