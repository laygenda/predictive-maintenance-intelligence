"""Task 3 - Transformasi: data tervalidasi -> dataset bersih siap analisis.

* Konsistensi tipe data dan nama kolom snake_case.
* Encoding ``type`` (kolom asli + ``type_encoded`` ordinal L=0, M=1, H=2).
* Feature engineering sederhana: ``temp_diff`` dan ``power_w``.
* Kategori Low/Medium/High (tertil, persentil 33,3 dan 66,7) untuk temperatur proses,
  kecepatan rotasi, torque, dan tool wear. Batas dicatat pada
  ``reports/category_thresholds.json`` agar dapat ditelusuri.

Kategori hanya dipakai untuk analisis dan dashboard; model memakai fitur numerik asli.
"""
from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd

from src.config import Paths

log = logging.getLogger(__name__)

CATEGORY_SOURCES = {
    "temperature_category": "process_temperature",
    "speed_category": "rotational_speed",
    "torque_category": "torque",
    "wear_category": "tool_wear",
}
TYPE_ORDER = {"L": 0, "M": 1, "H": 2}


def tertile_thresholds(series: pd.Series) -> tuple[float, float]:
    low, high = series.quantile([1 / 3, 2 / 3]).tolist()
    return round(float(low), 4), round(float(high), 4)


def categorize(series: pd.Series, low_cut: float, high_cut: float) -> pd.Series:
    """Low: <= low_cut; High: > high_cut; selainnya Medium."""
    return pd.Series(
        np.select([series <= low_cut, series > high_cut], ["Low", "High"], default="Medium"),
        index=series.index,
    )


def transform_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    out = df.copy()
    out["udi"] = out["udi"].astype("int64")
    for c in ("air_temperature", "process_temperature", "torque"):
        out[c] = out[c].astype("float64")
    for c in ("rotational_speed", "tool_wear", "machine_failure", "twf", "hdf", "pwf", "osf", "rnf"):
        out[c] = out[c].astype("int64")
    out["type"] = out["type"].astype(str).str.upper()
    out["type_encoded"] = out["type"].map(TYPE_ORDER).astype("int64")

    out["temp_diff"] = (out["process_temperature"] - out["air_temperature"]).round(4)
    out["power_w"] = (out["torque"] * out["rotational_speed"] * 2 * np.pi / 60).round(2)

    thresholds: dict[str, dict] = {}
    for target, source in CATEGORY_SOURCES.items():
        low, high = tertile_thresholds(out[source])
        out[target] = categorize(out[source], low, high)
        thresholds[target] = {"source_column": source, "low_max": low, "high_min_exclusive": high,
                              "method": "tertile (persentil 33.3 dan 66.7)"}
    out = out.drop_duplicates(subset="udi").sort_values("udi").reset_index(drop=True)
    return out, thresholds


def run() -> dict:
    paths = Paths.from_env()
    paths.ensure_dirs()
    if not paths.validated_parquet.exists():
        raise FileNotFoundError(f"Data tervalidasi belum ada: {paths.validated_parquet}")
    clean, thresholds = transform_dataframe(pd.read_parquet(paths.validated_parquet))
    clean.to_parquet(paths.clean_parquet, index=False)
    paths.thresholds_json.write_text(json.dumps(thresholds, indent=2), encoding="utf-8")
    log.info("Data bersih: %s baris x %s kolom", *clean.shape)
    return {"rows": int(len(clean)), "columns": int(clean.shape[1])}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run())
