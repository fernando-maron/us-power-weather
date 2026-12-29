# Short names for the commands we use all the time. Run them as `make <name>`.
# (The indentation below must be a tab, not spaces: make requires it.)

.PHONY: help test lint format check explore dbt dbt-ci dbt-docs airflow-env airflow-up airflow-down s3-sync dashboard chart chart-weather refresh

help:  ## List the commands
	@grep -E '^[a-z0-9-]+:.*##' Makefile | sed 's/:.*##/ -/'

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

dbt-docs:  ## Build dbt's documentation site and open it: http://localhost:8081 (Ctrl+C to stop)
	cd dbt && uv run dbt docs generate --profiles-dir . && uv run dbt docs serve --profiles-dir . --port 8081

airflow-env:  ## Create airflow/.env with fresh secrets (once)
	@test -f airflow/.env && echo "airflow/.env already exists" || { \
	  printf 'AIRFLOW_UID=%s\nFERNET_KEY=%s\nAIRFLOW__API_AUTH__JWT_SECRET=%s\n' \
	    "$$(id -u)" "$$(openssl rand -base64 32 | tr '+/' '-_')" "$$(openssl rand -hex 32)" > airflow/.env; \
	  chmod 600 airflow/.env; echo "created airflow/.env"; }

airflow-up:  ## Start Airflow (build the image first time): http://localhost:8080, user airflow
	docker compose -f airflow/docker-compose.yaml up -d --build

airflow-down:  ## Stop Airflow (its run history is kept; add -v to the command to wipe it)
	docker compose -f airflow/docker-compose.yaml down

s3-sync:  ## Copy new bronze files to the S3 bucket (adds files, never deletes). Dry run: make s3-sync ARGS=--dryrun
	aws s3 sync data/bronze s3://$$(cd terraform && terraform output -raw bronze_bucket)/bronze $(ARGS)

dashboard:  ## Open the dashboard in your browser: http://localhost:8501 (Ctrl+C to stop; stop `make dbt` first)
	uv run streamlit run src/us_power_weather/dashboard.py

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
