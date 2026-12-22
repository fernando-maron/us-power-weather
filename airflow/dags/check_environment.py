"""A DAG that checks the Airflow setup. It does not touch any data.

Trigger it by hand in the UI (it has no schedule). Each task checks one thing
the real DAGs will need, so if one fails you know what is missing:
  1. our package can be imported (the code is mounted and the venv works)
  2. dbt runs
  3. the EIA API key reached the container (we only say if it is set, never its value)
  4. the data folder is mounted and writable
"""

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PYTHON = "/opt/venv/bin/python"
DBT = "/opt/venv/bin/dbt"

with DAG(
    dag_id="check_environment",
    schedule=None,  # only runs when you trigger it
    catchup=False,
    tags=["setup"],
) as dag:
    BashOperator(
        task_id="import_our_package",
        bash_command=f"{PYTHON} -c 'import us_power_weather; print(us_power_weather.__file__)'",
        cwd="/opt/pipeline",
    )
    BashOperator(
        task_id="dbt_version",
        bash_command=f"{DBT} --version",
        cwd="/opt/pipeline/dbt",
    )
    BashOperator(
        task_id="eia_key_is_set",
        bash_command='test -n "$EIA_API_KEY" && echo "EIA_API_KEY is set"',
    )
    BashOperator(
        task_id="data_folder_is_writable",
        bash_command="touch data/.airflow_write_test && rm data/.airflow_write_test && echo ok",
        cwd="/opt/pipeline",
    )
