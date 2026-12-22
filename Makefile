# Short names for the commands we use all the time. Run them as `make <name>`.
# (The indentation below must be a tab, not spaces: make requires it.)

.PHONY: help test lint format check explore dbt dbt-ci dbt-docs chart chart-weather refresh

help:  ## List the commands
	@grep -E '^[a-z-]+:.*##' Makefile | sed 's/:.*##/ -/'

test:  ## Run the tests
	uv run pytest

lint:  ## Look for likely bugs and style problems (changes nothing)
	uv run ruff check .
	uv run ruff format --check .

format:  ## Fix the code style
	uv run ruff format .

check: lint test  ## Everything CI will run

explore:  ## Open the DuckDB web UI on the project's tables (http://localhost:4213)
	uv run python -m us_power_weather.explore

dbt:  ## Build the dbt models and run their tests (stop `make explore` first)
	cd dbt && uv run dbt build --profiles-dir .

dbt-ci:  ## Run dbt on tiny fake data in data/ci (this is what CI does; your real data is untouched)
	uv run python -m us_power_weather.ci_data
	cd dbt && WAREHOUSE_PATH=../data/ci/warehouse.duckdb uv run dbt build --profiles-dir . --vars '{bronze_dir: ../data/ci/bronze}'

dbt-docs:  ## Build dbt's documentation site and open it: http://localhost:8080 (Ctrl+C to stop)
	cd dbt && uv run dbt docs generate --profiles-dir . && uv run dbt docs serve --profiles-dir .

AREA ?= CISO
DAYS ?= 7
chart:  ## Draw the demand chart of one area: make chart AREA=CISO DAYS=7
	uv run python -m us_power_weather.chart --area $(AREA) --days $(DAYS)

chart-weather:  ## Draw demand against temperature for one area: make chart-weather AREA=CISO
	uv run python -m us_power_weather.chart_weather --area $(AREA)

refresh:  ## Fetch new data and rebuild everything: ingest, dbt, charts
	uv run python -m us_power_weather.ingest
	$(MAKE) dbt
	$(MAKE) chart AREA=$(AREA) DAYS=$(DAYS)
	$(MAKE) chart-weather AREA=$(AREA)
