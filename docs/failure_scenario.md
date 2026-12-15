# Skenario Kegagalan dan Pemulihan (untuk demo)

Tujuan: membuktikan pipeline mendeteksi masalah, menghentikan task downstream, mencatat error, dan pulih setelah
sumber diperbaiki.

Berkas uji `data/sample/ai4i2020_missing_torque.csv` adalah salinan dataset **tanpa kolom `Torque [Nm]`**
(dibuat oleh `python scripts/make_samples.py`).

## A. Melalui Airflow (Docker Compose) - untuk video demo

1. Buka Airflow UI http://localhost:8080 lalu jalankan DAG normal (Trigger DAG) -> semua task hijau.
2. Picu DAG dengan sumber rusak:
   ```bash
   docker compose exec airflow airflow dags trigger predictive_maintenance_dag \
     --conf '{"source_csv": "data/sample/ai4i2020_missing_torque.csv"}'
   ```
   atau di UI: Trigger DAG w/ config -> `{"source_csv": "data/sample/ai4i2020_missing_torque.csv"}`.
3. Hasil yang terlihat:
   - `ingest_data` hijau, `validate_data` **merah** (failed), task setelahnya **oranye (upstream_failed)**.
   - Log task `validate_data`: `DataValidationError: Kolom wajib tidak ditemukan: torque`.
   - `reports/alerts.log` berisi baris `ALERT Task gagal: validate_data ...` (dan webhook jika `ALERT_WEBHOOK_URL` diisi).
   - Dashboard -> halaman **Pipeline Monitoring**: run terbaru GAGAL, data quality `FAILED`.
4. Pemulihan: trigger DAG lagi tanpa `--conf` (memakai sumber asli) -> semua task hijau, `data_quality_report.json`
   kembali `PASSED`. Karena ingestion berupa upsert dan DuckDB dibangun ulang, tidak ada duplikasi data.

## B. Tanpa Airflow (runner lokal)

```bash
python scripts/run_pipeline.py --source data/sample/ai4i2020_missing_torque.csv   # gagal pada validate_data
cat reports/alerts.log
python scripts/run_pipeline.py                                                     # pulih
```
