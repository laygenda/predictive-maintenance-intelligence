"""Pengujian aturan kualitas data (kontrak data)."""
import json

import pandas as pd
import pytest

from src.config import Paths
from src.ingestion import ingest
from src.validation import validate
from src.validation.validate import DataValidationError, validate_dataframe


def _good_row(**over):
    row = {"UDI": "1", "Product ID": "M14860", "Type": "M", "Air temperature [K]": "298.1",
           "Process temperature [K]": "308.6", "Rotational speed [rpm]": "1551", "Torque [Nm]": "42.8",
           "Tool wear [min]": "0", "Machine failure": "0", "TWF": "0", "HDF": "0", "PWF": "0",
           "OSF": "0", "RNF": "0"}
    row.update(over)
    return row


def _frame(*rows):
    return pd.DataFrame(rows)


def test_full_dataset_meets_contract(full_source):
    ingest.run()
    result = validate.run()
    report = json.loads(Paths.from_env().dq_report.read_text(encoding="utf-8"))
    assert result["rows_valid"] == 10000 and result["rows_rejected"] == 0
    assert report["status"] == "PASSED"
    assert report["profiling"]["class_distribution"] == {"0": 9661, "1": 339}
    assert report["missing_values"] and sum(report["missing_values"].values()) == 0


def test_valid_row_passes():
    valid, rejected, report = validate_dataframe(_frame(_good_row()))
    assert len(valid) == 1 and rejected.empty and report["rows_rejected"] == 0


@pytest.mark.parametrize("override,reason", [
    ({"Type": "X"}, "invalid_type"),
    ({"Torque [Nm]": "-5"}, "torque_out_of_range"),
    ({"Torque [Nm]": "abc"}, "torque_not_numeric"),
    ({"Rotational speed [rpm]": "0"}, "rotational_speed_out_of_range"),
    ({"Rotational speed [rpm]": "1500.5"}, "rotational_speed_not_numeric"),
    ({"Tool wear [min]": "-1"}, "tool_wear_out_of_range"),
    ({"Machine failure": "2"}, "machine_failure_not_binary"),
    ({"Product ID": ""}, "missing_value"),
    ({"Air temperature [K]": "10"}, "air_temperature_out_of_range"),
])
def test_rule_violations_are_quarantined_with_reason(override, reason):
    df = _frame(_good_row(), _good_row(UDI="2", **override))
    valid, rejected, report = validate_dataframe(df)
    assert len(valid) == 1 and len(rejected) == 1
    assert reason in rejected["rejection_reason"].iloc[0]
    assert report["rule_violations"][reason] == 1


def test_duplicate_udi_is_rejected():
    valid, rejected, report = validate_dataframe(_frame(_good_row(), _good_row()))
    assert len(valid) == 1 and report["duplicates"]["duplicate_udi_rows"] == 1


def test_label_inconsistency_is_profiled_not_rejected():
    valid, rejected, report = validate_dataframe(_frame(_good_row(**{"Machine failure": "0", "RNF": "1"})))
    assert len(valid) == 1 and rejected.empty
    assert report["profiling"]["label_inconsistency_rows"] == 1


def test_missing_required_column_fails_pipeline(broken_source):
    ingest.run()
    with pytest.raises(DataValidationError, match="torque"):
        validate.run()
    report = json.loads(Paths.from_env().dq_report.read_text(encoding="utf-8"))
    assert report["status"] == "FAILED" and "torque" in report["schema"]["missing"]
    assert not Paths.from_env().validated_parquet.exists()


def test_too_many_rejections_fails(workdir, monkeypatch):
    bad = _frame(*[_good_row(UDI=str(i), Type="Z") for i in range(1, 11)])
    csv = workdir / "bad.csv"
    bad.to_csv(csv, index=False)
    monkeypatch.setenv("SOURCE_CSV", str(csv))
    ingest.run()
    with pytest.raises(DataValidationError):
        validate.run()
