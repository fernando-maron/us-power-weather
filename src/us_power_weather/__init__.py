"""us-power-weather: a batch pipeline for how weather drives US electricity demand.

Modules, in the order the data flows:
    config, http       settings, and one function that calls an API with retries
    eia, weather       fetch the two sources
    bronze, ingest     save the raw answers as files, for every area
    dashboard_data     read the gold tables for the dashboard
    dashboard          the Streamlit page
    chart, chart_weather   static charts (PNG)
    explore            a DuckDB web UI over every layer
    ci_data            tiny fake data for CI

Cleaning and modelling happen in dbt (the dbt/ folder), not in Python.
"""
