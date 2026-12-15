import numpy as np
import pandas as pd
import pytest

from src.config import MODEL_FEATURES, REQUIRED_COLUMNS, normalize_column_name
from src.validation.validate import coerce_decimal


@pytest.mark.parametrize("raw,expected", [
    ("Air temperature [K]", "air_temperature"),
    ("Rotational speed [rpm]", "rotational_speed"),
    ("Product ID", "product_id"),
    ("UDI", "udi"),
    ("Machine failure", "machine_failure"),
])
def test_normalize_column_name(raw, expected):
    assert normalize_column_name(raw) == expected


def test_required_columns_complete():
    assert len(REQUIRED_COLUMNS) == 14 and "torque" in REQUIRED_COLUMNS


def test_model_features_exclude_leakage_and_identifiers():
    forbidden = {"twf", "hdf", "pwf", "osf", "rnf", "udi", "product_id", "machine_failure"}
    assert len(MODEL_FEATURES) == 6
    assert not forbidden & set(MODEL_FEATURES)


def test_coerce_decimal_repairs_mangled_column():
    s = pd.Series(["298.01.00", "308.06.00", "309", "04.06", "46.03", "76.06.00"])
    # kolom memuat pola ddd.dd.dd -> mode perbaikan aktif
    values, repaired = coerce_decimal(s)
    assert values.tolist() == [298.1, 308.6, 309.0, 4.6, 46.3, 76.6]
    assert repaired == 5


def test_coerce_decimal_leaves_clean_column_untouched():
    values, repaired = coerce_decimal(pd.Series(["298.1", "46.3", "3.8"]))
    assert values.tolist() == [298.1, 46.3, 3.8]
    assert repaired == 0


def test_coerce_decimal_invalid_becomes_nan():
    values, _ = coerce_decimal(pd.Series(["298.01.00", "abc", ""]))
    assert values.iloc[0] == 298.1 and np.isnan(values.iloc[1]) and np.isnan(values.iloc[2])
