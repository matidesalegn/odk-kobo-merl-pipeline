"""The MERL pipeline: extract, check and write back, assess, build, evaluate, export, report.

Airflow only schedules. Each task runs one `merl` command in the project's own environment, so the same steps
work from a terminal. DuckDB takes one writer at a time, so tasks run in a line and only one run is active.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import yaml
from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.empty import EmptyOperator
from airflow.sdk import DAG

ROOT = Path(os.environ.get("MERL_ROOT", Path(__file__).resolve().parents[2]))
SETTINGS = yaml.safe_load((ROOT / "config" / "operations.yaml").read_text())
STEPS = {
    "extract": ("merl extract", "New, edited, reviewed and deleted records since the watermark."),
    "checks_and_write_back": ("merl hfc", "High-frequency checks. Flags go back to Central as review states and comments."),
    "data_quality": ("merl dqa", "Data quality assessment against the five standards."),
    "dbt_build": ("merl marts", "Indicators, tracking table and quality marts, with their tests."),
    "evaluate": ("merl evaluate", "The registered analysis."),
    "export": ("merl export", "Aggregated files for Power BI and the tracking table."),
    "report": ("merl report", "Quarterly report in HTML and PDF."),
}


def alert(context) -> None:
    """One line in alerts.log for every failed task."""
    run = ROOT / "data" / "run" / os.environ.get("MERL_RUN", "demo")
    ti = context["ti"]
    with (run / "alerts.log").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"alert": "pipeline task failed", "dag": ti.dag_id, "task": ti.task_id, "run": ti.run_id}) + "\n")


with DAG(
    "merl_pipeline",
    description="Survey records to indicators, exports and report (synthetic data)",
    schedule=timedelta(minutes=SETTINGS["schedule_minutes"]),
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    default_args={"retries": SETTINGS["retries"], "retry_delay": timedelta(minutes=SETTINGS["retry_delay_minutes"]), "on_failure_callback": alert},
    doc_md=__doc__,
    tags=["merl", "synthetic"],
) as dag:
    previous = None
    for task_id, (command, doc) in STEPS.items():
        task = BashOperator(task_id=task_id, bash_command=f"uv run --frozen {command}", cwd=str(ROOT), append_env=True, doc_md=doc)
        if previous:
            previous >> task
        previous = task
    # Runs even when a step failed, because that is when submissions wait.
    freshness = BashOperator(task_id="freshness", bash_command="uv run --frozen merl freshness", cwd=str(ROOT), append_env=True, retries=0, trigger_rule="all_done",
                             doc_md="New submissions must be in the indicators in time.")
    previous >> freshness
    # Fails when any step failed, so a passing freshness check cannot hide a broken run.
    done = EmptyOperator(task_id="done", trigger_rule="all_success")
    [previous, freshness] >> done
