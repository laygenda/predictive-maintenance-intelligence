"""Task 5 - Pelatihan dan evaluasi Random Forest (binary classification).

* Data dibaca dari DuckDB (hasil pipeline) -> hasil model dapat ditelusuri.
* Enam fitur: type, air_temperature, process_temperature, rotational_speed, torque, tool_wear.
  Kolom TWF/HDF/PWF/OSF/RNF TIDAK dipakai (target leakage).
* Split stratified 70/15/15; threshold dipilih pada validation set, bukan test set.
* ``class_weight="balanced"`` untuk menangani ketidakseimbangan kelas (tanpa SMOTE).
"""
from __future__ import annotations

import json
import logging

import duckdb
import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from src.config import CATEGORICAL_FEATURES, MODEL_FEATURES, NUMERIC_FEATURES, TARGET, Paths
from src.modeling.evaluate import choose_threshold, compute_metrics, plot_confusion_matrix
from src.monitoring.run_log import utc_now

log = logging.getLogger(__name__)
RANDOM_STATE = 42
RF_PARAMS = {"n_estimators": 300, "min_samples_leaf": 2, "class_weight": "balanced",
             "random_state": RANDOM_STATE, "n_jobs": -1}

DATA_SQL = """
SELECT pt.type_code AS type, f.air_temperature, f.process_temperature, f.rotational_speed,
       f.torque, f.tool_wear, fs.machine_failure
FROM fact_machine_observation f
JOIN dim_product_type pt USING (product_type_key)
JOIN dim_failure_status fs USING (failure_status_key)
ORDER BY f.udi
"""


def build_pipeline() -> Pipeline:
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ("num", "passthrough", NUMERIC_FEATURES),
    ])
    return Pipeline([("preprocess", pre), ("model", RandomForestClassifier(**RF_PARAMS))])


def split_data(df: pd.DataFrame):
    X, y = df[MODEL_FEATURES], df[TARGET]
    if y.value_counts().min() < 10:
        raise ValueError("Kelas minoritas terlalu sedikit (<10) untuk split stratified 70/15/15.")
    X_train, X_tmp, y_train, y_tmp = train_test_split(
        X, y, test_size=0.30, stratify=y, random_state=RANDOM_STATE)
    X_val, X_test, y_val, y_test = train_test_split(
        X_tmp, y_tmp, test_size=0.50, stratify=y_tmp, random_state=RANDOM_STATE)
    return X_train, X_val, X_test, y_train, y_val, y_test


def run() -> dict:
    paths = Paths.from_env()
    paths.ensure_dirs()
    if not paths.duckdb_path.exists():
        raise FileNotFoundError(f"Database belum ada: {paths.duckdb_path}")
    con = duckdb.connect(str(paths.duckdb_path), read_only=True)
    try:
        df = con.execute(DATA_SQL).df()
        audit = con.execute(
            "SELECT load_timestamp, rows_loaded, source_file FROM etl_load_audit "
            "ORDER BY load_timestamp DESC LIMIT 1").fetchone()
    finally:
        con.close()

    X_train, X_val, X_test, y_train, y_val, y_test = split_data(df)
    pipe = build_pipeline().fit(X_train, y_train)

    val_proba = pipe.predict_proba(X_val)[:, 1]
    threshold = choose_threshold(y_val, val_proba)
    val_metrics = compute_metrics(y_val, val_proba, threshold)
    test_metrics = compute_metrics(y_test, pipe.predict_proba(X_test)[:, 1], threshold)

    names = pipe.named_steps["preprocess"].get_feature_names_out()
    importances = sorted(
        ({"feature": str(n).split("__", 1)[-1], "importance": round(float(v), 4)}
         for n, v in zip(names, pipe.named_steps["model"].feature_importances_, strict=True)),
        key=lambda d: d["importance"], reverse=True)

    joblib.dump(pipe, paths.model_path)
    plot_confusion_matrix(test_metrics["confusion_matrix"], paths.confusion_matrix_png)
    metrics = {
        "trained_at": utc_now(),
        "model": "RandomForestClassifier (scikit-learn Pipeline + ColumnTransformer)",
        "features": MODEL_FEATURES,
        "target": TARGET,
        "hyperparameters": {k: v for k, v in RF_PARAMS.items() if k != "n_jobs"},
        "imbalance_strategy": "class_weight=balanced, stratified split, threshold dari validation",
        "threshold": val_metrics["threshold"],
        "data": {
            "rows": int(len(df)), "failures": int(df[TARGET].sum()),
            "split": {"train": int(len(X_train)), "validation": int(len(X_val)), "test": int(len(X_test))},
            "failures_per_split": {"train": int(y_train.sum()), "validation": int(y_val.sum()),
                                   "test": int(y_test.sum())},
            "duckdb_last_load": {"load_timestamp": audit[0], "rows_loaded": audit[1],
                                 "source_file": audit[2]} if audit else None,
        },
        "validation": val_metrics,
        "test": test_metrics,
        "feature_importance": importances,
    }
    paths.metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    log.info("Model disimpan. Test recall=%s precision=%s", test_metrics["recall"], test_metrics["precision"])
    return {"threshold": metrics["threshold"], "test_recall": test_metrics["recall"],
            "test_precision": test_metrics["precision"], "test_f1": test_metrics["f1"],
            "test_pr_auc": test_metrics["pr_auc"]}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run())
