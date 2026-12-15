"""Task 4 - Analytical storage: Parquet bersih -> DuckDB (Star Schema + view analitik)."""
from __future__ import annotations

import logging

import duckdb
import pandas as pd

from src.config import Paths
from src.monitoring.run_log import utc_now

log = logging.getLogger(__name__)


def run() -> dict:
    paths = Paths.from_env()
    paths.ensure_dirs()
    if not paths.clean_parquet.exists():
        raise FileNotFoundError(f"Data bersih belum ada: {paths.clean_parquet}")
    clean = pd.read_parquet(paths.clean_parquet)

    con = duckdb.connect(str(paths.duckdb_path))
    try:
        con.execute("BEGIN TRANSACTION")
        con.execute((paths.sql_dir / "schema.sql").read_text(encoding="utf-8"))
        con.register("clean_df", clean)

        con.execute("""
            INSERT INTO dim_product_type VALUES
              (1, 'L', 'Low quality'), (2, 'M', 'Medium quality'), (3, 'H', 'High quality')""")
        con.execute("""
            INSERT INTO dim_failure_status VALUES (1, 0, 'Normal'), (2, 1, 'Failure')""")
        con.execute("""
            INSERT INTO dim_operation_profile
            SELECT ROW_NUMBER() OVER (ORDER BY temperature_category, speed_category,
                                               torque_category, wear_category),
                   temperature_category, speed_category, torque_category, wear_category
            FROM (SELECT DISTINCT temperature_category, speed_category, torque_category,
                                  wear_category FROM clean_df)""")
        con.execute("""
            INSERT INTO fact_machine_observation
            SELECT c.udi, pt.product_type_key, fs.failure_status_key, op.operation_profile_key,
                   c.product_id, c.air_temperature, c.process_temperature, c.rotational_speed,
                   c.torque, c.tool_wear, c.source_file, c.ingestion_timestamp
            FROM clean_df c
            JOIN dim_product_type pt ON pt.type_code = c.type
            JOIN dim_failure_status fs ON fs.machine_failure = c.machine_failure
            JOIN dim_operation_profile op
              ON op.temperature_category = c.temperature_category
             AND op.speed_category = c.speed_category
             AND op.torque_category = c.torque_category
             AND op.wear_category = c.wear_category""")
        con.execute("INSERT INTO fact_failure_mode SELECT udi, twf, hdf, pwf, osf, rnf FROM clean_df")

        loaded = con.execute("SELECT COUNT(*) FROM fact_machine_observation").fetchone()[0]
        if loaded != len(clean):
            raise RuntimeError(f"Jumlah baris fakta ({loaded}) != data bersih ({len(clean)})")
        source = str(clean["source_file"].iloc[0]) if "source_file" in clean.columns else None
        con.execute("INSERT INTO etl_load_audit VALUES (?, ?, ?)", [utc_now(), loaded, source])
        con.execute((paths.sql_dir / "analytics_views.sql").read_text(encoding="utf-8"))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.close()
    log.info("DuckDB dimuat: %s baris fakta", loaded)
    return {"fact_rows": int(loaded), "database": paths.duckdb_path.name}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run())
