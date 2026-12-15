import pandas as pd

from src.transformation.transform import categorize, tertile_thresholds, transform_dataframe


def _frame(n=30):
    return pd.DataFrame({
        "udi": range(1, n + 1), "product_id": [f"L{i}" for i in range(n)],
        "type": ["L", "M", "H"] * (n // 3),
        "air_temperature": [300 + i * 0.1 for i in range(n)],
        "process_temperature": [310 + i * 0.1 for i in range(n)],
        "rotational_speed": [1400 + i for i in range(n)],
        "torque": [30 + i * 0.5 for i in range(n)],
        "tool_wear": list(range(n)), "machine_failure": [0] * n,
        "twf": [0] * n, "hdf": [0] * n, "pwf": [0] * n, "osf": [0] * n, "rnf": [0] * n,
    })


def test_categorize_boundaries():
    s = pd.Series([1, 5, 9])
    assert categorize(s, 3, 7).tolist() == ["Low", "Medium", "High"]


def test_tertile_thresholds_split_data_roughly_in_thirds():
    s = pd.Series(range(1, 91))
    low, high = tertile_thresholds(s)
    cats = categorize(s, low, high).value_counts()
    assert set(cats.values) == {30}


def test_transform_adds_expected_columns():
    out, thresholds = transform_dataframe(_frame())
    for col in ("type_encoded", "temp_diff", "power_w", "temperature_category",
                "speed_category", "torque_category", "wear_category"):
        assert col in out.columns
    assert out["type_encoded"].tolist()[:3] == [0, 1, 2]
    assert set(thresholds) == {"temperature_category", "speed_category", "torque_category", "wear_category"}
    assert (out["temp_diff"].round(2) == 10.0).all()


def test_transform_is_deterministic_and_unique_udi():
    a, _ = transform_dataframe(_frame())
    b, _ = transform_dataframe(_frame())
    pd.testing.assert_frame_equal(a, b)
    assert a["udi"].is_unique
