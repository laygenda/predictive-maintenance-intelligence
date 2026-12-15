"""Titik masuk task pipeline. Dipakai oleh DAG Airflow dan runner lokal (scripts/run_pipeline.py).

Setiap task dibungkus ``run_task`` sehingga status/durasi/metrik tercatat pada
``reports/pipeline_runs.jsonl`` dan tampil di halaman Pipeline Monitoring dashboard.
"""
from __future__ import annotations

import json

from src.config import Paths
from src.monitoring.run_log import run_task, utc_now


def ingest_data(run_id=None, source_csv=None):
    from src.ingestion import ingest
    return run_task("ingest_data", lambda: ingest.run(source_csv=source_csv), run_id)


def validate_data(run_id=None):
    from src.validation import validate
    return run_task("validate_data", validate.run, run_id)


def transform_data(run_id=None):
    from src.transformation import transform
    return run_task("transform_data", transform.run, run_id)


def load_duckdb(run_id=None):
    from src.storage import load_duckdb as loader
    return run_task("load_duckdb", loader.run, run_id)


def run_analytics(run_id=None):
    from src.analytics import analysis
    return run_task("run_analytics", analysis.run, run_id)


def train_model(run_id=None):
    from src.modeling import train
    return run_task("train_model", train.run, run_id)


def publish_results(run_id=None):
    def _publish():
        paths = Paths.from_env()
        summary = {"run_id": run_id, "published_at": utc_now(), "status": "SUCCESS", "outputs": {}}
        for name, path in {
            "raw_parquet": paths.raw_parquet, "clean_parquet": paths.clean_parquet,
            "duckdb": paths.duckdb_path, "data_quality_report": paths.dq_report,
            "analytics_summary": paths.analytics_json, "model": paths.model_path,
            "model_metrics": paths.metrics_path,
        }.items():
            summary["outputs"][name] = {"path": str(path.relative_to(paths.root)) if path.is_relative_to(paths.root) else str(path),
                                        "exists": path.exists()}
        if paths.metrics_path.exists():
            m = json.loads(paths.metrics_path.read_text(encoding="utf-8"))
            summary["model_test_metrics"] = m["test"]
        missing = [k for k, v in summary["outputs"].items() if not v["exists"]]
        if missing:
            raise FileNotFoundError(f"Output pipeline tidak lengkap: {missing}")
        paths.summary_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return {"outputs_checked": len(summary["outputs"])}
    return run_task("publish_results", _publish, run_id)


PIPELINE = [ingest_data, validate_data, transform_data, load_duckdb, run_analytics,
            train_model, publish_results]
