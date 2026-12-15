# Predictive Maintenance Intelligence

**An End-to-End Data Processing Workflow for Industrial Machine Failure Analysis and Prediction**

Proyek UAS Praktikum Data Processing Workflow - D4 Sains Data Terapan, PENS.

Pipeline end-to-end yang mengolah data operasional mesin (AI4I 2020) dari CSV mentah menjadi tabel analitik
DuckDB (Star Schema), analisis kegagalan, dan model klasifikasi biner Random Forest, dengan orkestrasi Apache Airflow,
dashboard Streamlit, pengujian otomatis, CI/CD (GitHub Actions), dan deployment Docker Compose.

| Komponen | Teknologi |
|---|---|
| Pengolahan data | Python, Pandas |
| Raw / processed storage | Parquet |
| Analytical storage | DuckDB (Star Schema + view analitik) |
| Orkestrasi | Apache Airflow 2.10 (SequentialExecutor, lokal) |
| Machine learning | scikit-learn Random Forest (binary classification) |
| Dashboard | Streamlit |
| Testing | Pytest (unit, data quality, DAG, integrasi) |
| CI/CD & deployment | GitHub Actions, Docker Compose |

## 1. Masalah dan pertanyaan penelitian

Mengidentifikasi observasi mesin yang berindikasi **gagal** dari karakteristik operasionalnya (temperatur, kecepatan putar,
torque, tool wear, tipe produk), sambil memastikan kualitas, konsistensi, dan keterlacakan data lewat workflow yang
dapat dijalankan ulang.

| RQ | Pertanyaan | Pendekatan |
|---|---|---|
| RQ1 | Karakteristik dan distribusi data operasional | EDA |
| RQ2 | Distribusi kegagalan menurut tipe produk dan karakteristik operasional | Statistical analysis |
| RQ3 | Hubungan temperatur, rpm, torque, tool wear dengan kegagalan | Comparative analysis |
| RQ4 | Kemampuan Random Forest membedakan normal vs failure | Binary classification |
| RQ5 | Kemampuan workflow menjaga kualitas, konsistensi, keterlacakan | Pipeline evaluation |

## 2. Dataset

AI4I 2020 Predictive Maintenance Dataset - UCI Machine Learning Repository
(https://archive.ics.uci.edu/dataset/601/ai4i, DOI 10.24432/C5HS5C, lisensi CC BY 4.0). 10.000 observasi, 14 kolom,
**data sintetis**, tanpa timestamp pengukuran. Kelas sangat tidak seimbang: Normal 9.661 (96,61%), Failure 339 (3,39%).
Detail: [docs/data_dictionary.md](docs/data_dictionary.md).

Keterbatasan: karena tidak ada waktu pengukuran, proyek hanya mengklasifikasikan status per observasi - **bukan**
memprediksi waktu kerusakan atau Remaining Useful Life.

> **Temuan kualitas data:** berkas `data/source/ai4i2020.csv` yang disertakan memakai pemisah `;` dan angka desimal rusak
> (mis. `298.01.00` = 298,1). Pipeline mendeteksi delimiter otomatis dan memperbaiki format ini pada tahap validasi
> (hasil perbaikan diverifikasi sama dengan statistik resmi dataset). Jumlah nilai yang diperbaiki tercatat di
> `reports/data_quality_report.json` -> `repairs`.

## 3. Arsitektur

Diagram lengkap (Mermaid): [docs/architecture.md](docs/architecture.md).

```
CSV -> ingest_data -> validate_data -> transform_data -> load_duckdb -> run_analytics --+
                           |                                  +-------> train_model ----+-> publish_results
                    (karantina + laporan DQ)                                   Streamlit membaca DuckDB, model, dan log
```

## 4. Struktur repository

```
├── dags/predictive_maintenance_dag.py   # DAG Airflow (7 task)
├── src/
│   ├── config.py                        # path, kontrak data, parameter
│   ├── ingestion/ingest.py              # CSV -> Parquet (idempotent)
│   ├── validation/validate.py           # kontrak data, karantina, laporan DQ
│   ├── transformation/transform.py      # cleaning, encoding, kategori
│   ├── storage/load_duckdb.py           # Star Schema + view
│   ├── analytics/analysis.py            # statistik, uji, gambar EDA
│   ├── modeling/{train,evaluate}.py     # Random Forest, threshold, metrik
│   ├── monitoring/run_log.py            # log eksekusi + alerting
│   └── pipeline_tasks.py                # titik masuk task (DAG & runner)
├── dashboard/app.py                     # Streamlit (4 halaman)
├── sql/{schema,analytics_views}.sql
├── scripts/{run_pipeline,make_samples}.py
├── tests/{unit,data_quality,dags,integration}/
├── data/{source,sample,raw,interim,quarantine,processed}/
├── database/ artifacts/ reports/ docs/
├── .github/workflows/ci.yml
├── Dockerfile  docker-compose.yml  docker/start_airflow.sh
└── requirements.txt  pyproject.toml  Makefile  .env.example
```

## 5. Menjalankan proyek

Prasyarat: Python 3.11 (3.10-3.12 juga berfungsi untuk bagian non-Airflow). Docker opsional untuk Airflow + dashboard.

### A. Cara tercepat - tanpa Docker/Airflow

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/run_pipeline.py       # menjalankan 7 task berurutan
streamlit run dashboard/app.py       # buka http://localhost:8501
```

Output yang dihasilkan: `data/raw`, `data/interim`, `data/processed`, `database/predictive_maintenance.duckdb`,
`artifacts/` (model, metrik, confusion matrix), `reports/` (laporan DQ, ringkasan analitik, gambar, log eksekusi).

### B. Dengan Airflow + dashboard (Docker Compose) - untuk demo

```bash
cp .env.example .env                 # Linux: isi AIRFLOW_UID dengan hasil `id -u`; ganti password admin
docker compose up -d --build
```

| Layanan | URL |
|---|---|
| Airflow UI | http://localhost:8080 (user/password dari `.env`) |
| Dashboard | http://localhost:8501 |

Menjalankan pipeline:

```bash
# manual
docker compose exec airflow airflow dags trigger predictive_maintenance_dag
# terjadwal: DAG memakai schedule "@daily" dan di-unpause otomatis saat container start
```

Atau klik tombol **Trigger DAG** di Airflow UI. Setelah run selesai, buka dashboard. Hentikan: `docker compose down`.

> DuckDB hanya mengizinkan satu proses penulis. Selama task `load_duckdb` berjalan, dashboard dapat gagal membaca
> sesaat; muat ulang halaman setelah task selesai.

### C. Airflow tanpa Docker (opsional)

```bash
pip install "apache-airflow==2.10.5" \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-2.10.5/constraints-3.11.txt
export AIRFLOW_HOME=$PWD/.airflow AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags AIRFLOW__CORE__LOAD_EXAMPLES=False
export PYTHONPATH=$PWD
airflow standalone                    # UI di http://localhost:8080, password ada di .airflow/standalone_admin_password.txt
```

## 6. Skenario kegagalan (wajib demo)

Langkah lengkap: [docs/failure_scenario.md](docs/failure_scenario.md). Ringkasnya:

```bash
python scripts/run_pipeline.py --source data/sample/ai4i2020_missing_torque.csv   # validate_data GAGAL, task lain dihentikan
cat reports/alerts.log                                                             # error tercatat
python scripts/run_pipeline.py                                                     # pulih setelah sumber diperbaiki
```

Pada Airflow: picu DAG dengan `--conf '{"source_csv": "data/sample/ai4i2020_missing_torque.csv"}'`.
Notifikasi webhook opsional lewat `ALERT_WEBHOOK_URL`.

## 7. Pengujian

```bash
python -m pytest            # semua pengujian
python -m pytest tests/unit tests/data_quality tests/dags tests/integration
python -m ruff check .      # linting
```

| Jenis | Isi |
|---|---|
| Unit | normalisasi kolom, perbaikan desimal, transformasi, threshold/metrik, idempotency ingestion, logging task |
| Data quality | kontrak data pada dataset penuh, tiap aturan ditolak dengan alasan, skema rusak menggagalkan pipeline |
| DAG | tidak ada import error, 7 task, dependensi, retry, jadwal (butuh Airflow terpasang; otomatis dilewati jika tidak) |
| Integrasi | pipeline penuh pada sampel 2.000 baris, keterlacakan, dan dapat dijalankan ulang |

## 8. CI/CD dan deployment

`push/pull request` -> GitHub Actions (`.github/workflows/ci.yml`): lint (ruff) -> unit -> data quality -> DAG ->
integrasi -> validasi `docker compose config` -> build image. Deployment: `docker compose up -d --build`.
Tidak ada secret di repository; gunakan `.env` (di-ignore Git) berdasarkan `.env.example`.

## 9. Hasil contoh

Contoh hasil eksekusi pada data penuh (nilai dapat sedikit berbeda antar versi library):

| Metrik (test, threshold dari validation) | Nilai |
|---|---|
| Recall | ~0,75 |
| Precision | ~0,54 |
| F1 | ~0,62 |
| PR-AUC | ~0,70 |

Angka final yang dilaporkan harus diambil dari `artifacts/model_metrics.json` hasil run Anda. Karena kelas Failure
sangat sedikit (sekitar 51 observasi pada data uji), metrik bervariasi cukup besar antar split - bahas ini sebagai
keterbatasan di laporan.

## 10. Keterbatasan

Data sintetis dan tanpa dimensi waktu; ketidakseimbangan kelas tinggi; Airflow dikonfigurasi lokal (SequentialExecutor)
untuk demonstrasi; DuckDB satu penulis.

## 11. Lisensi dan atribusi

Kode: gunakan sesuai kebutuhan akademik. Dataset: CC BY 4.0 - UCI Machine Learning Repository, AI4I 2020 Predictive
Maintenance Dataset, DOI 10.24432/C5HS5C.
