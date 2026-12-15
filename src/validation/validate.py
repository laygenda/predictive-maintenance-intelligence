"""Task 2 - Data validation (kontrak data) dan karantina baris tidak valid.

Alur:
1. Pemeriksaan skema (kolom wajib). Kolom wajib hilang -> pipeline GAGAL (fatal).
2. Konversi tipe, termasuk perbaikan format desimal rusak (mis. ``298.01.00`` -> 298.1).
3. Aturan per baris (tipe, rentang, duplikat UDI, missing, label 0/1).
   Baris yang melanggar dikarantina beserta alasannya.
4. Jika proporsi baris ditolak > ``MAX_REJECT_RATIO`` -> pipeline GAGAL.
5. Profiling konsistensi label ``Machine failure`` vs mode kegagalan (dicatat, bukan ditolak).

Output: ``reports/data_quality_report.json`` (selalu ditulis, juga saat gagal).
"""
from __future__ import annotations

import json
import logging
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    FAILURE_MODES,
    MAX_REJECT_RATIO,
    POSITIVE_COLUMNS,
    RANGES,
    REQUIRED_COLUMNS,
    VALID_TYPES,
    Paths,
    normalize_column_name,
)
from src.monitoring.run_log import utc_now

log = logging.getLogger(__name__)

META_COLUMNS = ["ingestion_timestamp", "source_file"]
NULL_TOKENS = {"", "nan", "null", "none", "na"}
INT_COLUMNS = ["udi", "rotational_speed", "tool_wear", "machine_failure", *FAILURE_MODES]
FLOAT_COLUMNS = ["air_temperature", "process_temperature", "torque"]


class DataValidationError(Exception):
    """Data tidak memenuhi kontrak sehingga pipeline dihentikan."""


def _text(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip()


def _is_missing(txt: pd.Series) -> pd.Series:
    return txt.isna() | txt.str.lower().isin(NULL_TOKENS).fillna(True)


def coerce_decimal(series: pd.Series) -> tuple[pd.Series, int]:
    """Ubah teks ke float; kembalikan (nilai, jumlah nilai yang diperbaiki).

    Beberapa ekspor CSV merusak desimal satu digit: 298.1 -> ``298.01.00`` dan
    46.3 -> ``46.03`` (atau ``46.03.00``). Perbaikan HANYA diterapkan pada kolom yang
    memuat pola ``ddd.dd.dd`` (bukti kerusakan) dan pada nilai berpola ``X.0D[.00]``.
    Nilai lain yang tidak dapat diurai menjadi NaN dan dikarantina.
    """
    txt = _text(series)
    plain = pd.to_numeric(txt.str.replace(",", ".", regex=False), errors="coerce")
    plain = plain.astype("float64")
    mangled_column = bool(txt.str.fullmatch(r"\d+\.\d{2}\.\d{2}").fillna(False).any())
    if not mangled_column:
        return plain, 0
    parts = txt.str.extract(r"^(\d+)\.0(\d)(?:\.00)?$")
    ok = parts[0].notna()
    fixed = pd.to_numeric(parts[0], errors="coerce") + pd.to_numeric(parts[1], errors="coerce") / 10
    values = plain.copy()
    values[ok] = fixed[ok].astype("float64")
    return values, int(ok.sum())


def _coerce_int(series: pd.Series) -> pd.Series:
    num = pd.to_numeric(_text(series), errors="coerce").astype("float64")
    return num.where(num == np.floor(num))  # non-integer -> NaN


def validate_dataframe(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    df = raw.copy()
    df.columns = [normalize_column_name(c) if c not in META_COLUMNS else c for c in df.columns]
    n_rows = len(df)

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    extra_cols = [c for c in df.columns if c not in REQUIRED_COLUMNS and c not in META_COLUMNS]
    report: dict[str, Any] = {
        "rows_in": n_rows,
        "schema": {"required": REQUIRED_COLUMNS, "missing": missing_cols, "unexpected": extra_cols},
    }
    if missing_cols:
        report["errors"] = [f"Kolom wajib tidak ditemukan: {', '.join(missing_cols)}"]
        return pd.DataFrame(), df, report

    # ---- missing values (pada data mentah)
    txt = {c: _text(df[c]) for c in REQUIRED_COLUMNS}
    missing_mask = pd.DataFrame({c: _is_missing(txt[c]) for c in REQUIRED_COLUMNS})
    report["missing_values"] = {c: int(v) for c, v in missing_mask.sum().items()}

    # ---- konversi tipe
    typed = pd.DataFrame(index=df.index)
    repairs: dict[str, int] = {}
    for c in FLOAT_COLUMNS:
        typed[c], n_fixed = coerce_decimal(df[c])
        if n_fixed:
            repairs[c] = n_fixed
    for c in INT_COLUMNS:
        typed[c] = _coerce_int(df[c])
    typed["product_id"] = txt["product_id"]
    typed["type"] = txt["type"].str.upper()
    report["repairs"] = {
        "decimal_format_repaired": repairs,
        "note": "Format desimal rusak (mis. '298.01.00') dikonversi ke nilai numerik (298.1).",
    }

    # ---- aturan per baris (True = melanggar)
    viol = pd.DataFrame(index=df.index)
    viol["missing_value"] = missing_mask.any(axis=1)
    viol["udi_not_integer"] = typed["udi"].isna() & ~missing_mask["udi"]
    viol["duplicate_udi"] = typed["udi"].notna() & typed["udi"].duplicated(keep="first")
    viol["invalid_type"] = ~typed["type"].isin(VALID_TYPES) & ~missing_mask["type"]
    for col in FLOAT_COLUMNS + ["rotational_speed", "tool_wear"]:
        lo, hi = RANGES[col]
        value = typed[col]
        not_numeric = value.isna() & ~missing_mask[col]
        out_range = value.notna() & ((value < lo) | (value > hi))
        if col in POSITIVE_COLUMNS:
            out_range |= value.notna() & (value <= 0)
        viol[f"{col}_not_numeric"] = not_numeric
        viol[f"{col}_out_of_range"] = out_range
    for col in ["machine_failure", *FAILURE_MODES]:
        viol[f"{col}_not_binary"] = ~typed[col].isin([0, 1]) & ~missing_mask[col]

    rejected_mask = viol.any(axis=1)
    cols = np.array(viol.columns)
    reasons = pd.Series(
        [",".join(cols[row]) for row in viol[rejected_mask].to_numpy()],
        index=viol.index[rejected_mask], dtype="object",
    )
    report["duplicates"] = {"duplicate_udi_rows": int(viol["duplicate_udi"].sum())}
    report["rule_violations"] = {k: int(v) for k, v in viol.sum().items() if int(v) > 0}

    valid = typed[~rejected_mask].copy()
    for c in INT_COLUMNS:
        valid[c] = valid[c].astype("int64")
    for c in META_COLUMNS:
        if c in df.columns:
            valid[c] = df.loc[~rejected_mask, c].astype(str)
    valid["product_id"] = valid["product_id"].astype(str)
    valid["type"] = valid["type"].astype(str)
    valid = valid[REQUIRED_COLUMNS + [c for c in META_COLUMNS if c in valid.columns]]

    rejected = df[rejected_mask].copy()
    rejected["rejection_reason"] = reasons.reindex(rejected.index)

    # ---- profiling konsistensi label (tidak menolak baris)
    if len(valid):
        any_mode = valid[FAILURE_MODES].max(axis=1)
        mismatch = valid["machine_failure"] != any_mode
        report["profiling"] = {
            "label_inconsistency_rows": int(mismatch.sum()),
            "failure_flag_without_mode": int(((valid["machine_failure"] == 1) & (any_mode == 0)).sum()),
            "mode_without_failure_flag": int(((valid["machine_failure"] == 0) & (any_mode == 1)).sum()),
            "sample_udi": [int(u) for u in valid.loc[mismatch, "udi"].head(10)],
            "note": "Dicatat sebagai hasil profiling; baris tidak ditolak.",
            "class_distribution": {str(k): int(v) for k, v in valid["machine_failure"].value_counts().items()},
            "process_not_above_air": int((valid["process_temperature"] <= valid["air_temperature"]).sum()),
        }
    report.update({
        "rows_valid": int(len(valid)), "rows_rejected": int(rejected_mask.sum()),
        "reject_ratio": round(float(rejected_mask.mean()) if n_rows else 0.0, 6),
    })
    return valid, rejected, report


def run() -> dict:
    paths = Paths.from_env()
    paths.ensure_dirs()
    if not paths.raw_parquet.exists():
        raise FileNotFoundError(f"Raw parquet belum ada, jalankan ingestion dahulu: {paths.raw_parquet}")
    raw = pd.read_parquet(paths.raw_parquet)
    valid, rejected, report = validate_dataframe(raw)

    errors = list(report.get("errors", []))
    if not errors:
        if report["rows_valid"] == 0:
            errors.append("Tidak ada baris valid.")
        elif report["reject_ratio"] > MAX_REJECT_RATIO:
            errors.append(
                f"Proporsi baris ditolak {report['reject_ratio']:.1%} melebihi batas "
                f"{MAX_REJECT_RATIO:.0%}."
            )
    report["generated_at"] = utc_now()
    report["status"] = "FAILED" if errors else ("PASSED_WITH_QUARANTINE" if report["rows_rejected"] else "PASSED")
    report["errors"] = errors
    paths.dq_report.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    if len(rejected):
        rejected.astype(str).to_parquet(paths.rejected_parquet, index=False)
    if errors:
        raise DataValidationError("; ".join(errors))

    valid.to_parquet(paths.validated_parquet, index=False)
    log.info("Validasi %s: %s valid, %s ditolak", report["status"], report["rows_valid"], report["rows_rejected"])
    return {
        "status": report["status"], "rows_in": report["rows_in"], "rows_valid": report["rows_valid"],
        "rows_rejected": report["rows_rejected"],
        "values_repaired": int(sum(report["repairs"]["decimal_format_repaired"].values())),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run())
