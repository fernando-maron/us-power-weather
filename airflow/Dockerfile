# The Airflow image, plus our project's packages.
#
# Airflow ships its own Python packages, pinned to work together. Installing dbt
# next to them can clash. So our packages go in a SEPARATE virtualenv (/opt/venv),
# and the DAG tasks call that Python directly. Airflow's packages stay untouched.
#
# Only the dependencies are installed here. Our own code (src/, dbt/) and the
# data are mounted from your PC by docker-compose, so editing a file takes
# effect at once, with no rebuild.
FROM apache/airflow:3.4.1

USER root
# uv: the same installer we use on the PC, pinned to the same version.
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
RUN mkdir -p /opt/venv /opt/pipeline && chown -R airflow:0 /opt/venv /opt/pipeline

USER airflow
WORKDIR /opt/pipeline
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PYTHONPATH=/opt/pipeline/src

# --locked: use exactly the versions in uv.lock. --no-dev: skip pytest, ruff...
COPY --chown=airflow:0 pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
