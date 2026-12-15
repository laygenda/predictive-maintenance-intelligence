"""Membuat data/sample/: sampel 2.000 baris dan salinan uji tanpa kolom Torque (skenario gagal)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import CODE_ROOT  # noqa: E402
from src.ingestion.ingest import read_source  # noqa: E402


def main() -> None:
    src = CODE_ROOT / "data" / "source" / "ai4i2020.csv"
    out = CODE_ROOT / "data" / "sample"
    out.mkdir(parents=True, exist_ok=True)
    df = read_source(src)
    sample = df.sample(n=2000, random_state=42).sort_values("UDI", key=lambda s: s.astype(int))
    sample.to_csv(out / "ai4i2020_sample.csv", sep=";", index=False, encoding="utf-8-sig")
    broken = df.drop(columns=["Torque [Nm]"])
    broken.to_csv(out / "ai4i2020_missing_torque.csv", sep=";", index=False, encoding="utf-8-sig")
    print("Dibuat:", *(p.name for p in sorted(out.glob("*.csv"))))


if __name__ == "__main__":
    main()
