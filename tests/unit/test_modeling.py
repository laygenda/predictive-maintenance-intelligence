import numpy as np

from src.modeling.evaluate import choose_threshold, compute_metrics


def test_choose_threshold_separates_classes():
    y = np.array([0, 0, 0, 0, 1, 1])
    proba = np.array([0.05, 0.1, 0.2, 0.3, 0.7, 0.9])
    t = choose_threshold(y, proba)
    assert 0.3 < t <= 0.7


def test_compute_metrics_counts():
    y = np.array([0, 0, 1, 1])
    proba = np.array([0.1, 0.6, 0.4, 0.9])
    m = compute_metrics(y, proba, 0.5)
    assert m["confusion_matrix"] == {"tn": 1, "fp": 1, "fn": 1, "tp": 1}
    assert m["recall"] == 0.5 and m["precision"] == 0.5 and m["accuracy"] == 0.5
