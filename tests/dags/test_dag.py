"""Pengujian DAG. Pengujian struktur memakai Airflow bila terpasang; pengujian teks selalu berjalan."""
from pathlib import Path

import pytest

DAG_FILE = Path(__file__).resolve().parents[2] / "dags" / "predictive_maintenance_dag.py"
EXPECTED = ["ingest_data", "validate_data", "transform_data", "load_duckdb",
            "run_analytics", "train_model", "publish_results"]


def test_dag_file_declares_all_tasks():
    text = DAG_FILE.read_text(encoding="utf-8")
    for task in EXPECTED:
        assert f'task_id="{task}"' in text


def test_dag_has_no_import_errors_and_correct_structure():
    pytest.importorskip("airflow")
    from airflow.models import DagBag

    bag = DagBag(dag_folder=str(DAG_FILE.parent), include_examples=False)
    assert not bag.import_errors, bag.import_errors
    dag = bag.dags.get("predictive_maintenance_dag")  # tanpa akses metadata DB
    assert dag is not None
    assert sorted(dag.task_ids) == sorted(EXPECTED)
    assert dag.catchup is False and dag.schedule_interval == "@daily"

    def downstream(t):
        return sorted(dag.get_task(t).downstream_task_ids)

    assert downstream("ingest_data") == ["validate_data"]
    assert downstream("validate_data") == ["transform_data"]
    assert downstream("transform_data") == ["load_duckdb"]
    assert downstream("load_duckdb") == ["run_analytics", "train_model"]
    assert downstream("run_analytics") == ["publish_results"]
    assert downstream("train_model") == ["publish_results"]
    assert dag.get_task("validate_data").retries == 0
    assert all(t.retries == 1 for t in dag.tasks if t.task_id != "validate_data")
