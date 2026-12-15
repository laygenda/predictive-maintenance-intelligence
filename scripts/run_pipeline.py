"""Runner lokal tanpa Airflow (urutan task sama dengan DAG).

Contoh:
    python scripts/run_pipeline.py
    python scripts/run_pipeline.py --source data/sample/ai4i2020_missing_torque.csv
"""
from __future__ import annotations

import argparse
import logging
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import pipeline_tasks  # noqa: E402
from src.monitoring.run_log import send_alert  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", help="Path CSV sumber (default: data/source/ai4i2020.csv)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    run_id = f"local__{uuid.uuid4().hex[:8]}"
    print(f"Run ID: {run_id}")
    for task in pipeline_tasks.PIPELINE:
        name = task.__name__
        try:
            result = task(run_id=run_id, source_csv=args.source) if name == "ingest_data" else task(run_id=run_id)
        except Exception as exc:  # noqa: BLE001
            send_alert(f"Task gagal: {name}", f"{type(exc).__name__}: {exc}", run_id=run_id)
            print(f"[GAGAL] {name}: {type(exc).__name__}: {exc}\nTask berikutnya dihentikan. Lihat reports/alerts.log")
            return 1
        print(f"[OK]    {name}: {result}")
    print("Pipeline selesai.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
