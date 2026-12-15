"""Menjalankan seluruh pipeline pada sampel data dan memeriksa keterlacakan hasil."""
import json

import duckdb

from src import pipeline_tasks
from src.config import Paths
from src.monitoring.run_log import read_runs


def test_pipeline_end_to_end_on_sample(workdir):
    for task in pipeline_tasks.PIPELINE:
        task(run_id="test-run")
    paths = Paths.from_env()

    for p in (paths.raw_parquet, paths.clean_parquet, paths.duckdb_path, paths.model_path,
              paths.metrics_path, paths.confusion_matrix_png, paths.dq_report,
              paths.analytics_json, paths.summary_json):
        assert p.exists(), p

    con = duckdb.connect(str(paths.duckdb_path), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM fact_machine_observation").fetchone()[0] == 2000
    assert con.execute("SELECT total_observations FROM vw_failure_summary").fetchone()[0] == 2000
    assert con.execute("SELECT COUNT(*) FROM dim_product_type").fetchone()[0] == 3
    con.close()

    metrics = json.loads(paths.metrics_path.read_text(encoding="utf-8"))
    assert metrics["data"]["rows"] == 2000
    assert not {"twf", "hdf", "pwf", "osf", "rnf"} & set(metrics["features"])
    assert 0 < metrics["threshold"] < 1

    statuses = {r["task"]: r["status"] for r in read_runs() if r["run_id"] == "test-run"}
    assert set(statuses.values()) == {"success"} and len(statuses) == 7


def test_pipeline_is_rerunnable(workdir):
    for _ in range(2):
        for task in pipeline_tasks.PIPELINE[:4]:
            task(run_id="rerun")
    con = duckdb.connect(str(Paths.from_env().duckdb_path), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM fact_machine_observation").fetchone()[0] == 2000
    assert con.execute("SELECT COUNT(*) FROM etl_load_audit").fetchone()[0] == 2
    con.close()
