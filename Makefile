.PHONY: install pipeline pipeline-fail dashboard test lint up down demo-failure samples
PY ?= python

install:
	$(PY) -m pip install -r requirements.txt

samples:
	$(PY) scripts/make_samples.py

pipeline:
	$(PY) scripts/run_pipeline.py

pipeline-fail:
	$(PY) scripts/run_pipeline.py --source data/sample/ai4i2020_missing_torque.csv

dashboard:
	streamlit run dashboard/app.py

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check .

up:
	docker compose up -d --build

down:
	docker compose down

# Skenario kegagalan lewat Airflow (container berjalan): picu DAG dengan sumber rusak
demo-failure:
	docker compose exec airflow airflow dags trigger predictive_maintenance_dag \
	  --conf '{"source_csv": "data/sample/ai4i2020_missing_torque.csv"}'
