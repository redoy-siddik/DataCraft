"""Tests for target task-type detection."""

from __future__ import annotations

import pandas as pd

from datacraft.engine.task import detect_task


def test_detect_task_classification_and_regression() -> None:
    assert detect_task(pd.Series(["cat", "dog", "bird"])) == "classification"
    assert detect_task(pd.Series([0, 1, 0, 1, 1])) == "classification"
    assert detect_task(pd.Series([True, False, True])) == "classification"
    # Integer-valued with <= 20 uniques -> classification.
    assert detect_task(pd.Series(list(range(20)))) == "classification"
    # Integer-valued float with <= 20 uniques -> classification.
    assert detect_task(pd.Series([0.0, 1.0, 2.0, None])) == "classification"
    # Continuous floats (even with few uniques) -> regression.
    assert detect_task(pd.Series([1.5, 2.5, 3.5, 4.5])) == "regression"
    # Integer with > 20 unique values -> regression.
    assert detect_task(pd.Series(list(range(21)))) == "regression"
