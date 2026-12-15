"""Konfigurasi terpusat: path, kontrak data, dan parameter pipeline.

Seluruh modul membaca path melalui ``Paths.from_env()`` sehingga lokasi output dapat
dialihkan (mis. ke folder sementara saat pengujian) dengan variabel lingkungan
``PROJECT_ROOT``. Sumber data dapat diganti dengan ``SOURCE_CSV``.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- kontrak data
RAW_COLUMNS = [
    "UDI", "Product ID", "Type", "Air temperature [K]", "Process temperature [K]",
    "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]", "Machine failure",
    "TWF", "HDF", "PWF", "OSF", "RNF",
]


def normalize_column_name(name: str) -> str:
    """'Air temperature [K]' -> 'air_temperature' (snake_case tanpa satuan)."""
    cleaned = re.sub(r"\[.*?\]", "", str(name)).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")


REQUIRED_COLUMNS = [normalize_column_name(c) for c in RAW_COLUMNS]
FAILURE_MODES = ["twf", "hdf", "pwf", "osf", "rnf"]
NUMERIC_FEATURES = [
    "air_temperature", "process_temperature", "rotational_speed", "torque", "tool_wear",
]
CATEGORICAL_FEATURES = ["type"]
MODEL_FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES  # enam fitur input model
TARGET = "machine_failure"
VALID_TYPES = ["L", "M", "H"]

# Rentang kewajaran (inklusif). Nilai di luar rentang -> baris dikarantina.
RANGES = {
    "air_temperature": (250.0, 400.0),
    "process_temperature": (250.0, 450.0),
    "rotational_speed": (1, 10000),
    "torque": (0.0, 500.0),
    "tool_wear": (0, 1000),
}
POSITIVE_COLUMNS = ["air_temperature", "process_temperature", "rotational_speed", "torque"]

# Jika proporsi baris ditolak melebihi batas ini, validasi dinyatakan GAGAL.
MAX_REJECT_RATIO = 0.05

TASK_ORDER = [
    "ingest_data", "validate_data", "transform_data", "load_duckdb",
    "run_analytics", "train_model", "publish_results",
]


@dataclass(frozen=True)
class Paths:
    root: Path
    code_root: Path = CODE_ROOT

    @classmethod
    def from_env(cls) -> "Paths":
        return cls(root=Path(os.environ.get("PROJECT_ROOT", CODE_ROOT)))

    def _p(self, *parts: str) -> Path:
        return self.root.joinpath(*parts)

    @property
    def source_csv(self) -> Path:
        value = os.environ.get("SOURCE_CSV")
        if value:
            p = Path(value)
            return p if p.is_absolute() else self.root / p
        return self._p("data", "source", "ai4i2020.csv")

    @property
    def raw_parquet(self) -> Path:
        return self._p("data", "raw", "machine_observations.parquet")

    @property
    def validated_parquet(self) -> Path:
        return self._p("data", "interim", "machine_observations_validated.parquet")

    @property
    def rejected_parquet(self) -> Path:
        return self._p("data", "quarantine", "machine_observations_rejected.parquet")

    @property
    def clean_parquet(self) -> Path:
        return self._p("data", "processed", "machine_observations_clean.parquet")

    @property
    def duckdb_path(self) -> Path:
        return self._p("database", "predictive_maintenance.duckdb")

    @property
    def reports_dir(self) -> Path:
        return self._p("reports")

    @property
    def figures_dir(self) -> Path:
        return self._p("reports", "figures")

    @property
    def dq_report(self) -> Path:
        return self._p("reports", "data_quality_report.json")

    @property
    def thresholds_json(self) -> Path:
        return self._p("reports", "category_thresholds.json")

    @property
    def analytics_json(self) -> Path:
        return self._p("reports", "analytics_summary.json")

    @property
    def summary_json(self) -> Path:
        return self._p("reports", "pipeline_summary.json")

    @property
    def run_log(self) -> Path:
        return self._p("reports", "pipeline_runs.jsonl")

    @property
    def alerts_log(self) -> Path:
        return self._p("reports", "alerts.log")

    @property
    def artifacts_dir(self) -> Path:
        return self._p("artifacts")

    @property
    def model_path(self) -> Path:
        return self._p("artifacts", "random_forest_pipeline.joblib")

    @property
    def metrics_path(self) -> Path:
        return self._p("artifacts", "model_metrics.json")

    @property
    def confusion_matrix_png(self) -> Path:
        return self._p("artifacts", "confusion_matrix.png")

    @property
    def sql_dir(self) -> Path:
        return self.code_root / "sql"

    def ensure_dirs(self) -> None:
        for d in (
            self.raw_parquet.parent, self.validated_parquet.parent, self.rejected_parquet.parent,
            self.clean_parquet.parent, self.duckdb_path.parent, self.reports_dir,
            self.figures_dir, self.artifacts_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)
