"""Task 1 - Data ingestion: CSV sumber -> Parquet mentah (raw).

* Delimiter dideteksi otomatis (UCI asli memakai ``,`` sedangkan beberapa ekspor
  memakai ``;``) dan BOM UTF-8 ditangani.
* Seluruh kolom dibaca sebagai teks agar data mentah tersimpan apa adanya;
  konversi tipe dilakukan pada tahap validasi.
* Idempotent: baris dengan UDI yang sama diganti (upsert), sehingga menjalankan
  ulang tidak menambah duplikasi.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from src.config import Paths, normalize_column_name
from src.monitoring.run_log import utc_now

log = logging.getLogger(__name__)


def detect_delimiter(path: Path) -> str:
    with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
        header = fh.readline()
    counts = {d: header.count(d) for d in (",", ";", "\t", "|")}
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        raise ValueError(f"Delimiter tidak dapat dideteksi pada header: {path}")
    return best


def read_source(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"File sumber tidak ditemukan: {path}")
    df = pd.read_csv(path, sep=detect_delimiter(path), dtype=str, encoding="utf-8-sig",
                     na_filter=False)
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty:
        raise ValueError(f"File sumber tidak berisi data: {path}")
    return df


def run(source_csv: str | Path | None = None) -> dict:
    paths = Paths.from_env()
    paths.ensure_dirs()
    if source_csv:
        src = Path(source_csv)
        src = src if src.is_absolute() else paths.root / src
    else:
        src = paths.source_csv

    new = read_source(src)
    rows_read = len(new)
    new["ingestion_timestamp"] = utc_now()
    new["source_file"] = src.name
    log.info("Membaca %s baris dari %s", rows_read, src)

    key = next((c for c in new.columns if normalize_column_name(c) == "udi"), None)
    combined = new
    if key and paths.raw_parquet.exists():
        existing = pd.read_parquet(paths.raw_parquet)
        if key in existing.columns:
            keep = existing[~existing[key].isin(set(new[key]))]
            if not keep.empty:  # concat dengan frame kosong akan membawa kolom lama
                combined = pd.concat([keep, new], ignore_index=True)

    combined.to_parquet(paths.raw_parquet, index=False)
    log.info("Raw parquet: %s baris -> %s", len(combined), paths.raw_parquet)
    return {
        "rows_read": rows_read, "rows_in_raw": int(len(combined)),
        "source_file": src.name, "columns": int(new.shape[1] - 2),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run())
