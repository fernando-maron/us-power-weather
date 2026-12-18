"""Draw one chart: hourly demand of one grid area, from the gold table.

Reads fct_hourly_demand (built by `make dbt`) and writes a PNG:
  - solid line: demand EIA is not going to change any more
  - dashed line: provisional demand, EIA may still revise it
  - orange line: EIA's own day-ahead forecast

Run it from the project folder:
    make chart AREA=CISO
"""

import argparse
import logging
from datetime import timedelta
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")  # draw to a file, not to a window
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker

from us_power_weather import config

log = logging.getLogger(__name__)

ONE_HOUR = timedelta(hours=1)
WAREHOUSE = Path("data/warehouse.duckdb")
CHART_DIR = Path("data/charts")
CHART_DAYS = 7  # the chart shows this many days, ending at the newest hour

# Colors from a palette checked for color-blind readers (blue and orange).
BLUE = "#257de0"
ORANGE = "#f47230"
TEXT = "#191919"
TEXT_LIGHT = "#666666"


def load_rows(area, warehouse=WAREHOUSE):
    """Read one area from the gold table, oldest hour first.

    Each row is (hour_utc, demand_mwh, forecast_mwh, is_provisional).
    """
    con = duckdb.connect(str(warehouse), read_only=True)
    rows = con.execute(
        "SELECT hour_utc, demand_mwh, forecast_mwh, is_provisional "
        "FROM fct_hourly_demand WHERE area = ? ORDER BY hour_utc",
        [area],
    ).fetchall()
    con.close()
    return rows


def split_demand(rows):
    """Split the demand into (final, provisional) lists of (hour, demand).

    Hours with no demand yet are left out. A final point that sits right before
    a provisional hour is also added to the provisional list, so the two lines
    touch there. Hours that were never fetched again after turning 3 days old
    stay provisional, so final hours can be scattered: we make no assumption
    that they come in one block.
    """
    final = [(hour, d) for hour, d, _, prov in rows if d is not None and not prov]
    provisional = [(hour, d) for hour, d, _, prov in rows if d is not None and prov]
    provisional_hours = {hour for hour, _ in provisional}
    touching = [(hour, d) for hour, d in final if hour + ONE_HOUR in provisional_hours]
    return final, sorted(provisional + touching)


def with_gaps(points):
    """Put an empty point after every hole, so the line breaks instead of crossing it."""
    result = []
    for i, (hour, value) in enumerate(points):
        result.append((hour, value))
        has_next = i + 1 < len(points)
        if has_next and points[i + 1][0] - hour > ONE_HOUR:
            result.append((hour + ONE_HOUR, float("nan")))
    return result


def days_between_ticks(first, last, max_ticks=8):
    """How many days apart the date labels on the x axis should be.

    A few days get one label per day; a month gets one every few days, so the
    labels never crowd each other.
    """
    span_days = (last - first).days + 1
    return max(1, -(-span_days // max_ticks))  # round up


def last_days(rows, days):
    """Keep only the rows of the last `days` days, counted back from the newest hour."""
    if not rows:
        return rows
    newest = rows[-1][0]
    return [row for row in rows if row[0] > newest - timedelta(days=days)]


def draw(area, rows, out_dir=CHART_DIR):
    """Draw the chart for one area and return the path of the PNG."""
    city = next(a.city for a in config.AREAS if a.code == area)
    final, provisional = split_demand(rows)
    forecast = with_gaps([(hour, f) for hour, _, f, _ in rows if f is not None])
    final = with_gaps(final)
    provisional = with_gaps(provisional)

    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=150)

    if forecast:
        ax.plot(
            *zip(*forecast), color=ORANGE, linewidth=1.6, label="EIA day-ahead forecast"
        )
        ax.annotate(
            "forecast",
            xy=forecast[-1],
            xytext=(6, 0),
            textcoords="offset points",
            color=TEXT_LIGHT,
            fontsize=9,
            va="center",
        )
    if final:
        ax.plot(
            *zip(*final),
            color=BLUE,
            linewidth=2,
            marker="o",
            markersize=3,
            label="Demand (final)",
        )
    if provisional:
        ax.plot(
            *zip(*provisional),
            color=BLUE,
            linewidth=2,
            linestyle=(0, (4, 3)),
            label="Demand (provisional, EIA may revise)",
        )

    ax.set_title(f"{area} ({city}): hourly electricity demand", loc="left", color=TEXT)
    ax.set_ylabel("MWh per hour", color=TEXT_LIGHT)
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    # One tick per day at midnight, labelled with the date only (no hours).
    first, last = rows[0][0], rows[-1][0]
    ax.xaxis.set_major_locator(
        mdates.DayLocator(interval=days_between_ticks(first, last))
    )
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=TEXT_LIGHT)
    ax.legend(
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.12),
        ncol=3,
        labelcolor=TEXT,
        fontsize=9,
    )
    fig.text(
        0.01,
        0.01,
        "Source: U.S. Energy Information Administration (EIA). Times in UTC.",
        color=TEXT_LIGHT,
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"demand_{area}.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def build_chart(area, warehouse=WAREHOUSE, out_dir=CHART_DIR, days=CHART_DAYS):
    """Load one area from gold and draw its last `days` days.

    Raises ValueError for an unknown area or an empty table.
    """
    codes = [a.code for a in config.AREAS]
    if area not in codes:
        raise ValueError(f"Unknown area {area!r}. Choose one of: {', '.join(codes)}")
    rows = load_rows(area, warehouse)
    if not rows:
        raise ValueError(f"No rows for {area} in the gold table. Run make dbt first.")
    return draw(area, last_days(rows, days), out_dir)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Draw the demand chart of one area.")
    parser.add_argument("--area", default="CISO", help="area code, e.g. CISO")
    parser.add_argument(
        "--days",
        type=int,
        default=CHART_DAYS,
        help="days to show (default: %(default)s)",
    )
    args = parser.parse_args()
    path = build_chart(args.area, days=args.days)
    log.info("chart written to %s", path)


if __name__ == "__main__":
    main()
