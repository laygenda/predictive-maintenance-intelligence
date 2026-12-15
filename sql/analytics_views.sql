CREATE OR REPLACE VIEW vw_failure_summary AS
SELECT
    COUNT(*)                                                         AS total_observations,
    SUM(CASE WHEN fs.machine_failure = 1 THEN 1 ELSE 0 END)          AS total_failures,
    SUM(CASE WHEN fs.machine_failure = 0 THEN 1 ELSE 0 END)          AS total_normal,
    ROUND(100.0 * SUM(CASE WHEN fs.machine_failure = 1 THEN 1 ELSE 0 END) / COUNT(*), 2)
                                                                     AS failure_rate_pct
FROM fact_machine_observation f
JOIN dim_failure_status fs USING (failure_status_key);

CREATE OR REPLACE VIEW vw_failure_by_product_type AS
SELECT
    pt.type_code,
    pt.type_description,
    COUNT(*)                                                         AS total_observations,
    SUM(CASE WHEN fs.machine_failure = 1 THEN 1 ELSE 0 END)          AS failures,
    ROUND(100.0 * SUM(CASE WHEN fs.machine_failure = 1 THEN 1 ELSE 0 END) / COUNT(*), 2)
                                                                     AS failure_rate_pct
FROM fact_machine_observation f
JOIN dim_product_type pt USING (product_type_key)
JOIN dim_failure_status fs USING (failure_status_key)
GROUP BY pt.type_code, pt.type_description
ORDER BY pt.type_code;

CREATE OR REPLACE VIEW vw_operational_statistics AS
SELECT
    fs.failure_status,
    COUNT(*)                              AS observations,
    ROUND(AVG(f.air_temperature), 3)      AS avg_air_temperature,
    ROUND(AVG(f.process_temperature), 3)  AS avg_process_temperature,
    ROUND(AVG(f.rotational_speed), 2)     AS avg_rotational_speed,
    ROUND(AVG(f.torque), 3)               AS avg_torque,
    ROUND(AVG(f.tool_wear), 2)            AS avg_tool_wear,
    ROUND(STDDEV(f.torque), 3)            AS std_torque,
    ROUND(STDDEV(f.rotational_speed), 2)  AS std_rotational_speed,
    ROUND(STDDEV(f.tool_wear), 2)         AS std_tool_wear,
    MIN(f.torque) AS min_torque, MAX(f.torque) AS max_torque,
    MIN(f.tool_wear) AS min_tool_wear, MAX(f.tool_wear) AS max_tool_wear
FROM fact_machine_observation f
JOIN dim_failure_status fs USING (failure_status_key)
GROUP BY fs.failure_status
ORDER BY fs.failure_status;

CREATE OR REPLACE VIEW vw_failure_mode_summary AS
SELECT 'TWF' AS failure_mode, 'Tool Wear Failure' AS description, COALESCE(SUM(twf), 0) AS occurrences FROM fact_failure_mode
UNION ALL SELECT 'HDF', 'Heat Dissipation Failure', COALESCE(SUM(hdf), 0) FROM fact_failure_mode
UNION ALL SELECT 'PWF', 'Power Failure',            COALESCE(SUM(pwf), 0) FROM fact_failure_mode
UNION ALL SELECT 'OSF', 'Overstrain Failure',       COALESCE(SUM(osf), 0) FROM fact_failure_mode
UNION ALL SELECT 'RNF', 'Random Failure',           COALESCE(SUM(rnf), 0) FROM fact_failure_mode;

CREATE OR REPLACE VIEW vw_failure_by_operation_profile AS
SELECT
    op.temperature_category, op.speed_category, op.torque_category, op.wear_category,
    COUNT(*)                                                         AS total_observations,
    SUM(CASE WHEN fs.machine_failure = 1 THEN 1 ELSE 0 END)          AS failures,
    ROUND(100.0 * SUM(CASE WHEN fs.machine_failure = 1 THEN 1 ELSE 0 END) / COUNT(*), 2)
                                                                     AS failure_rate_pct
FROM fact_machine_observation f
JOIN dim_operation_profile op USING (operation_profile_key)
JOIN dim_failure_status fs USING (failure_status_key)
GROUP BY ALL
ORDER BY failure_rate_pct DESC;
