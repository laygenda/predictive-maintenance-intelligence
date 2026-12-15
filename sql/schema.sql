-- Star Schema Predictive Maintenance Intelligence (DuckDB)
-- Dieksekusi ulang pada setiap load -> idempotent (tabel dibuat ulang dari data bersih).

DROP VIEW IF EXISTS vw_failure_summary;
DROP VIEW IF EXISTS vw_failure_by_product_type;
DROP VIEW IF EXISTS vw_operational_statistics;
DROP VIEW IF EXISTS vw_failure_mode_summary;
DROP VIEW IF EXISTS vw_failure_by_operation_profile;

DROP TABLE IF EXISTS fact_failure_mode;
DROP TABLE IF EXISTS fact_machine_observation;
DROP TABLE IF EXISTS dim_product_type;
DROP TABLE IF EXISTS dim_failure_status;
DROP TABLE IF EXISTS dim_operation_profile;

CREATE TABLE dim_product_type (
    product_type_key  INTEGER PRIMARY KEY,
    type_code         VARCHAR NOT NULL UNIQUE,
    type_description  VARCHAR NOT NULL
);

CREATE TABLE dim_failure_status (
    failure_status_key INTEGER PRIMARY KEY,
    machine_failure    INTEGER NOT NULL UNIQUE,
    failure_status     VARCHAR NOT NULL
);

CREATE TABLE dim_operation_profile (
    operation_profile_key INTEGER PRIMARY KEY,
    temperature_category  VARCHAR NOT NULL,
    speed_category        VARCHAR NOT NULL,
    torque_category       VARCHAR NOT NULL,
    wear_category         VARCHAR NOT NULL,
    UNIQUE (temperature_category, speed_category, torque_category, wear_category)
);

CREATE TABLE fact_machine_observation (
    udi                   INTEGER PRIMARY KEY,
    product_type_key      INTEGER NOT NULL REFERENCES dim_product_type (product_type_key),
    failure_status_key    INTEGER NOT NULL REFERENCES dim_failure_status (failure_status_key),
    operation_profile_key INTEGER NOT NULL REFERENCES dim_operation_profile (operation_profile_key),
    product_id            VARCHAR NOT NULL,
    air_temperature       DOUBLE  NOT NULL,
    process_temperature   DOUBLE  NOT NULL,
    rotational_speed      INTEGER NOT NULL,
    torque                DOUBLE  NOT NULL,
    tool_wear             INTEGER NOT NULL,
    source_file           VARCHAR,
    ingestion_timestamp   VARCHAR
);

-- Mode kegagalan disimpan terpisah (analisis pendukung, BUKAN fitur model).
CREATE TABLE fact_failure_mode (
    udi INTEGER PRIMARY KEY REFERENCES fact_machine_observation (udi),
    twf INTEGER, hdf INTEGER, pwf INTEGER, osf INTEGER, rnf INTEGER
);

-- Riwayat pemuatan (tidak dihapus antar eksekusi) untuk keterlacakan.
CREATE TABLE IF NOT EXISTS etl_load_audit (
    load_timestamp VARCHAR,
    rows_loaded    INTEGER,
    source_file    VARCHAR
);
