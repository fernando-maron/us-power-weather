"""The dashboard: how weather drives electricity demand in five US grid areas.

Run it from the project folder:
    make dashboard

Streamlit runs this file from top to bottom every time you click something in
the page. So read it top to bottom too: settings, then the sidebar, then the
numbers, then the two charts, then the notes.
"""

import os
from pathlib import Path

import altair as alt
import streamlit as st

from us_power_weather import config
from us_power_weather import dashboard_data as data

WAREHOUSE = Path(os.environ.get("DASHBOARD_WAREHOUSE", data.WAREHOUSE))

# Colors from a palette checked for color-blind readers (blue and orange).
BLUE = "#257de0"
DARK_BLUE = "#0b4a96"
ORANGE = "#f47230"

# What the person can pick: a label, and how many days it means (None = everything).
RANGES = {
    "Last 7 days": 7,
    "Last 30 days": 30,
    "Last 90 days": 90,
    "Last year": 365,
    "Everything (since 2024)": None,
}

st.set_page_config(page_title="US power and weather", layout="wide")


@st.cache_data(ttl=600)  # remember the answer for 10 minutes, so clicks feel instant
def load(area, days, warehouse):
    return data.load_hours(area, days, Path(warehouse))


# ---- the sidebar: two choices ----

st.sidebar.header("Choose")
area = st.sidebar.selectbox(
    "Grid area",
    config.AREAS,
    format_func=lambda a: f"{a.code} ({a.city})",
)
range_label = st.sidebar.selectbox("Period", list(RANGES), index=1)
days = RANGES[range_label]

# ---- the title ----

st.title("How does weather drive electricity demand in the US?")
st.write(
    "Hourly demand for five US grid areas, next to the air temperature of one "
    "city in each area. All times are UTC."
)

if not WAREHOUSE.exists():
    st.error(f"No warehouse found at {WAREHOUSE}. Run `make refresh` first.")
    st.stop()

hours = load(area.code, days, str(WAREHOUSE))
if hours["demand_mwh"].notna().sum() == 0:
    st.warning("There is no demand data for this choice.")
    st.stop()

# ---- three numbers ----

newest = hours.loc[hours["demand_mwh"].notna(), "hour_utc"].max()
columns = st.columns(3)
columns[0].metric("Newest hour with demand (UTC)", f"{newest:%Y-%m-%d %H:00}")
columns[1].metric("Average demand", f"{hours['demand_mwh'].mean():,.0f} MWh")
columns[2].metric(
    "Hours EIA may still revise", int(hours["is_provisional"].eq(True).sum())
)

# ---- chart 1: demand over time ----

st.subheader(f"Demand over time: {area.code} ({area.city})")
daily = days is None or days > data.DAILY_ABOVE_DAYS
each_point = "Each point is a daily average. " if daily else "Each point is one hour. "
st.caption(
    each_point + "The dashed line is demand EIA may still revise. "
    "Drag to move, scroll to zoom."
)

names = [data.FINAL, data.PROVISIONAL, data.FORECAST]
time_chart = (
    alt.Chart(data.demand_lines(hours, daily=daily))
    .mark_line()
    .encode(
        x=alt.X("hour_utc:T", title="Time (UTC)"),
        y=alt.Y("mwh:Q", title="Demand (MWh)", scale=alt.Scale(zero=False)),
        color=alt.Color(
            "series:N",
            scale=alt.Scale(domain=names, range=[BLUE, BLUE, ORANGE]),
            legend=alt.Legend(title=None, orient="bottom"),
        ),
        strokeDash=alt.StrokeDash(
            "series:N",
            scale=alt.Scale(domain=names, range=[[1, 0], [5, 4], [1, 0]]),
            legend=None,
        ),
        tooltip=[
            alt.Tooltip("hour_utc:T", title="Time (UTC)", format="%Y-%m-%d %H:%M"),
            alt.Tooltip("series:N", title="Line"),
            alt.Tooltip("mwh:Q", title="MWh", format=",.0f"),
        ],
    )
    .interactive(bind_y=False)
)
st.altair_chart(time_chart, width="stretch")

# ---- chart 2: demand against temperature ----

st.subheader("Demand against temperature")
st.caption(
    "Each dot is one hour. The dark line is the average demand in each 2-degree "
    "temperature band. This shows that the two move together. It does not prove "
    "that one causes the other: the time of day moves both."
)

dots, bands = data.temperature_dots(hours)
temperature_axis = alt.X(
    "temperature_c:Q", title="Air temperature (°C)", scale=alt.Scale(zero=False)
)
demand_axis = alt.Y("demand_mwh:Q", title="Demand (MWh)", scale=alt.Scale(zero=False))

dot_layer = (
    alt.Chart(dots)
    .mark_circle(size=25, opacity=0.25, color=BLUE)
    .encode(
        x=temperature_axis,
        y=demand_axis,
        tooltip=[
            alt.Tooltip("hour_utc:T", title="Time (UTC)", format="%Y-%m-%d %H:%M"),
            alt.Tooltip("temperature_c:Q", title="°C", format=".1f"),
            alt.Tooltip("demand_mwh:Q", title="MWh", format=",.0f"),
        ],
    )
)
band_layer = (
    alt.Chart(bands)
    .mark_line(color=DARK_BLUE, strokeWidth=3)
    .encode(
        x=temperature_axis,
        y=demand_axis,
        tooltip=[
            alt.Tooltip("temperature_c:Q", title="Band middle (°C)", format=".1f"),
            alt.Tooltip("demand_mwh:Q", title="Average MWh", format=",.0f"),
            alt.Tooltip("hours:Q", title="Hours in the band"),
        ],
    )
)
st.altair_chart(dot_layer + band_layer, width="stretch")

# ---- notes ----

with st.expander("What to know about this data"):
    st.markdown(
        """
- **Sources:** demand and EIA's day-ahead forecast from the
  [EIA API](https://www.eia.gov/opendata/); temperature from
  [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). This project is not endorsed by EIA.
- **One city stands for each grid area** (for example Philadelphia for PJM). An area is
  much bigger than one city, so this is a simplification.
- **Provisional hours:** EIA revises about 5% of hours, only in the first days. Recent
  hours are dashed in the first chart.
- **Gaps are left empty.** Some hours are missing at the source. Hours where EIA reported
  exactly 0 MWh (its data feed was down) are left out too.
- **Correlation, not cause:** the second chart shows two things moving together.
"""
    )
