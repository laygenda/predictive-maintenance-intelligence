#!/usr/bin/env bash
# Menjalankan Airflow ringan (SequentialExecutor + SQLite): migrasi DB, buat admin, scheduler, webserver.
set -euo pipefail

airflow db migrate
airflow users create \
  --username "${AIRFLOW_ADMIN_USER:-admin}" \
  --password "${AIRFLOW_ADMIN_PASSWORD:-admin}" \
  --firstname Admin --lastname User --role Admin --email admin@example.com || true

# DAG aktif otomatis agar jadwal @daily berjalan
airflow dags unpause predictive_maintenance_dag || true

airflow scheduler &
exec airflow webserver --port 8080
