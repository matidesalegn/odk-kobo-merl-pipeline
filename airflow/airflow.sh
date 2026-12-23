#!/usr/bin/env bash
# Airflow in its own virtual environment, so its many packages never mix with the project's.
#   ./airflow/airflow.sh setup        create the environment
#   ./airflow/airflow.sh standalone   scheduler and web page on http://localhost:8088 (AIRFLOW_PORT changes it)
#   ./airflow/airflow.sh <anything>   any other airflow command
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
version=3.4.1
export PATH="$here/.venv/bin:$PATH"
export AIRFLOW_HOME="$here/home" MERL_ROOT="$(dirname "$here")"
export AIRFLOW__CORE__DAGS_FOLDER="$here/dags" AIRFLOW__CORE__LOAD_EXAMPLES=false AIRFLOW__CORE__EXECUTOR=LocalExecutor
export AIRFLOW__API__PORT="${AIRFLOW_PORT:-8088}"
export AIRFLOW__API__BASE_URL="http://localhost:$AIRFLOW__API__PORT" AIRFLOW__API__HOST=127.0.0.1 AIRFLOW__CORE__PARALLELISM=4 AIRFLOW__DAG_PROCESSOR__REFRESH_INTERVAL=30
if [ "${1:-}" = setup ] || [ ! -x "$here/.venv/bin/airflow" ]; then
  uv venv --quiet --allow-existing --python 3.12 "$here/.venv"
  uv pip install --quiet --python "$here/.venv/bin/python" "apache-airflow==$version" apache-airflow-providers-standard pyyaml \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-$version/constraints-3.12.txt"
  [ "${1:-}" != setup ] || { "$here/.venv/bin/airflow" version; exit 0; }
fi
exec "$here/.venv/bin/airflow" "$@"
