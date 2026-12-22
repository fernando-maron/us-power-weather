# 3. Airflow in Docker, LocalExecutor, a 4-day window instead of catch-up

Status: accepted (2026-12-22), done in round 4.

## Context

Until round 4 a person typed `ingest` and then `make dbt`. A pipeline should run
on its own, retry when an API is slow, and be safe to run again. Airflow is the
usual tool for that, and recruiters know it.

Three choices shaped the setup: where Airflow runs, how it runs tasks, and what
happens when a day is missed (the PC was off).

## Options

**Where Airflow runs**
1. `pip install apache-airflow` next to the project. Airflow pins many packages,
   so it clashes with dbt and our own dependencies.
2. **Docker, from the official compose file**, with our dependencies in their
   own virtualenv inside the image.
3. A managed service (MWAA or similar). Costs money and hides how it works.

**How tasks run**
1. CeleryExecutor (the official default): adds redis, a worker and flower.
2. **LocalExecutor**: tasks run inside the scheduler. Four containers
   (Postgres, API server, scheduler, DAG processor), about 1.1 GB of memory.

**When a day is missed**
1. `catchup=True`: Airflow creates one run per missed day. Every run would fetch
   the same last 4 days, so they would repeat identical work.
2. **`catchup=False`, and every run fetches a window** (the last 4 days). The
   next run covers the missed days. A weekly DAG fetches 30 days as a safety net,
   and `ingest --days N` is the manual backfill.

## Decision

Option 2 for each question.

- The image is the official Airflow image plus `uv sync` into `/opt/venv`.
  Tasks call `/opt/venv/bin/python` and `/opt/venv/bin/dbt` with BashOperator,
  so Airflow's packages and ours never meet.
- `src/`, `dbt/` and `data/` are mounted from the PC: code edits need no rebuild,
  and bronze files and the warehouse land in the same folders as before.
- Two DAGs, both `ingest` then `dbt build`: `daily_refresh` (12:00 UTC, last 4
  days) and `weekly_backfill` (Sundays 15:00 UTC, last 30 days). Retries 2x, 10
  minutes apart. `max_active_runs=1`, because DuckDB has one writer.
- The window lengths live in `config.py`. The weekly DAG file repeats the number,
  and a test keeps them equal.
- Safe to repeat, and tested: `tests/test_idempotent.py` runs dbt twice and
  re-fetches the same hours; the gold tables stay identical.

## Consequences

- The daily run needs the PC and Docker on at 12:00 UTC. If not, nothing is lost:
  the next run covers 4 days, the weekly run 30. A longer gap is a manual
  `ingest --days N`.
- Hours stay provisional until fetched again after 3 days. A skipped stretch
  stays provisional until a longer run covers it.
- The container and the PC must not share dbt's cache (`dbt/target` stores
  absolute paths). The compose file points the container's dbt at `/tmp`. A real
  run found this, because CI never runs Airflow.
- The warehouse file allows one writer: stop `make explore` while a DAG runs.
- CI does not build the Airflow image or run the DAGs. It runs ruff, the
  tests (including one that reads the DAG files) and dbt on fake data. The DAGs
  were tested with `airflow dags test` on real data.
- To run it all the time, Airflow needs a machine that stays on. A free always-on
  VM is an idea for after round 6.
