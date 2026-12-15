"""DAG Airflow: Predictive Maintenance Intelligence.

ingest_data >> validate_data >> transform_data >> load_duckdb >> [run_analytics, train_model]
            >> publish_results

* Setiap task idempotent (replace/upsert) sehingga aman dijalankan ulang.
* Jika ``validate_data`` gagal, task downstream otomatis berstatus ``upstream_failed``.
* Sumber data dapat diganti saat trigger: ``--conf '{"source_csv": "data/sample/xxx.csv"}'``.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.python import PythonOperator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def notify_failure(context) -> None:
    """Callback kegagalan: tulis reports/alerts.log dan (opsional) kirim webhook."""
    from src.monitoring.run_log import send_alert

    ti = context["task_instance"]
    send_alert(
        title=f"Task gagal: {ti.task_id}",
        message=str(context.get("exception")),
        dag_id=ti.dag_id, run_id=context.get("run_id"), try_number=ti.try_number,
        log_url=getattr(ti, "log_url", None),
    )


def _ingest(**context):
    from src import pipeline_tasks
    conf = (context.get("dag_run").conf or {}) if context.get("dag_run") else {}
    return pipeline_tasks.ingest_data(run_id=context["run_id"], source_csv=conf.get("source_csv"))


def _make(name: str):
    def _callable(**context):
        from src import pipeline_tasks
        return getattr(pipeline_tasks, name)(run_id=context["run_id"])
    _callable.__name__ = f"_{name}"
    return _callable


default_args = {
    "owner": "data-team",
    "retries": 1,
    "retry_delay": timedelta(seconds=30),
    "on_failure_callback": notify_failure,
}

with DAG(
    dag_id="predictive_maintenance_dag",
    description="End-to-end data processing workflow AI4I 2020 (ingest -> DuckDB -> model)",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    tags=["predictive-maintenance", "duckdb", "ml"],
) as dag:
    ingest_data = PythonOperator(task_id="ingest_data", python_callable=_ingest)
    # Pelanggaran kontrak data bersifat deterministik, jadi tidak perlu retry.
    validate_data = PythonOperator(task_id="validate_data", python_callable=_make("validate_data"), retries=0)
    transform_data = PythonOperator(task_id="transform_data", python_callable=_make("transform_data"))
    load_duckdb = PythonOperator(task_id="load_duckdb", python_callable=_make("load_duckdb"))
    run_analytics = PythonOperator(task_id="run_analytics", python_callable=_make("run_analytics"))
    train_model = PythonOperator(task_id="train_model", python_callable=_make("train_model"))
    publish_results = PythonOperator(task_id="publish_results", python_callable=_make("publish_results"))

    (ingest_data >> validate_data >> transform_data >> load_duckdb
     >> [run_analytics, train_model] >> publish_results)
