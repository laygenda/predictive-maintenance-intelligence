# Arsitektur dan Data Flow

## Arsitektur sistem

```mermaid
flowchart LR
    SRC[("ai4i2020.csv<br/>UCI AI4I 2020")] --> ING
    subgraph AF["Apache Airflow - predictive_maintenance_dag"]
        ING[ingest_data] --> VAL[validate_data] --> TRF[transform_data] --> LD[load_duckdb]
        LD --> ANA[run_analytics]
        LD --> TRN[train_model]
        ANA --> PUB[publish_results]
        TRN --> PUB
    end
    ING --> RAW[("data/raw<br/>Parquet")]
    VAL --> INT[("data/interim<br/>validated")]
    VAL -. baris ditolak .-> QUA[("data/quarantine")]
    VAL --> DQ[/"reports/data_quality_report.json"/]
    TRF --> CLN[("data/processed<br/>clean Parquet")]
    LD --> DB[("DuckDB<br/>Star Schema + views")]
    ANA --> REP[/"reports/analytics_summary.json<br/>reports/figures"/]
    TRN --> ART[/"artifacts/*.joblib, metrics, confusion matrix"/]
    DB --> DASH
    ART --> DASH
    LOG[/"reports/pipeline_runs.jsonl<br/>reports/alerts.log"/] --> DASH
    AF -. status task .-> LOG
    DASH["Streamlit Dashboard<br/>Overview | Operational | Prediction | Monitoring"]
```

## Alur data

1. **Ingestion** - CSV (delimiter dideteksi otomatis) dibaca sebagai teks, diberi metadata
   `ingestion_timestamp` dan `source_file`, disimpan ke Parquet. Upsert berdasarkan `UDI` (idempotent).
2. **Validation** - skema, tipe, rentang, duplikat, missing, label biner. Format desimal rusak diperbaiki
   dan dilaporkan. Baris tidak valid dikarantina dengan alasan; skema rusak atau penolakan > 5% menghentikan pipeline.
3. **Transformation** - snake_case, tipe konsisten, encoding `type`, `temp_diff`, `power_w`, kategori tertil.
4. **Load DuckDB** - Star Schema dibangun ulang dari data bersih (replace) + view analitik + `etl_load_audit`.
5. **Analytics** - statistik, uji Mann-Whitney, korelasi Spearman, gambar EDA (dibaca dari DuckDB).
6. **Train** - Random Forest (6 fitur, stratified 70/15/15, threshold dari validation) (dibaca dari DuckDB).
7. **Publish** - memeriksa kelengkapan output dan menulis `reports/pipeline_summary.json`.

## Star Schema

```mermaid
erDiagram
    DIM_PRODUCT_TYPE ||--o{ FACT_MACHINE_OBSERVATION : categorizes
    DIM_FAILURE_STATUS ||--o{ FACT_MACHINE_OBSERVATION : classifies
    DIM_OPERATION_PROFILE ||--o{ FACT_MACHINE_OBSERVATION : describes
    FACT_MACHINE_OBSERVATION ||--o| FACT_FAILURE_MODE : "has modes"
    DIM_PRODUCT_TYPE { int product_type_key PK
        string type_code
        string type_description }
    DIM_FAILURE_STATUS { int failure_status_key PK
        int machine_failure
        string failure_status }
    DIM_OPERATION_PROFILE { int operation_profile_key PK
        string temperature_category
        string speed_category
        string torque_category
        string wear_category }
    FACT_MACHINE_OBSERVATION { int udi PK
        int product_type_key FK
        int failure_status_key FK
        int operation_profile_key FK
        string product_id
        double air_temperature
        double process_temperature
        int rotational_speed
        double torque
        int tool_wear }
    FACT_FAILURE_MODE { int udi PK
        int twf
        int hdf
        int pwf
        int osf
        int rnf }
```

Dataset tidak memiliki timestamp pengukuran sehingga tidak ada `dim_datetime`.
Tabel tambahan `etl_load_audit` mencatat riwayat pemuatan untuk keterlacakan.

## Keterlacakan (lineage)

Setiap baris fakta membawa `source_file` dan `ingestion_timestamp`. Model dan analisis membaca langsung
dari DuckDB; `model_metrics.json` menyimpan `duckdb_last_load` (waktu dan jumlah baris pemuatan terakhir).
Setiap task menulis satu baris ke `reports/pipeline_runs.jsonl` (run_id, status, durasi, metrik) yang dibaca
halaman Pipeline Monitoring.

## Alur CI/CD

```mermaid
flowchart LR
    A[Commit & Push] --> B[GitHub Actions]
    B --> C[ruff lint]
    C --> D[Unit test]
    D --> E[Data quality test]
    E --> F[DAG test]
    F --> G[Integration test]
    G --> H{Semua lulus?}
    H -- Tidak --> X[CI gagal - perbaiki kode]
    H -- Ya --> I[Validasi compose + build Docker image]
    I --> J[Deploy: docker compose up -d]
```
