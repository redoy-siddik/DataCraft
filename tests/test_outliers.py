"""Tests for outlier handling (IQR, guarded Z-score, train-fit winsorization)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from datacraft.engine.outliers import apply_iqr, apply_winsor, apply_zscore, fit_winsor_limits


def test_iqr_filters_and_aligns_y() -> None:
    x = pd.DataFrame({"val": [10.0, 11.0, 12.0, 11.5, 10.5, 100.0]})
    y = pd.Series([0, 0, 1, 1, 0, 1], name="target")
    warnings: list[str] = []

    x_out, y_out = apply_iqr(x, y, ["val"], warnings)
    assert len(x_out) == 5
    assert 100.0 not in x_out["val"].tolist()
    assert x_out.index.equals(y_out.index)
    assert warnings


def test_iqr_keeps_nan_rows() -> None:
    x = pd.DataFrame({"val": [10.0, 11.0, 12.0, 11.5, np.nan, 100.0]})
    y = pd.Series([0, 0, 1, 1, 0, 1], name="target")
    warnings: list[str] = []

    x_out, y_out = apply_iqr(x, y, ["val"], warnings)
    assert len(x_out) == 5
    assert x_out["val"].isna().sum() == 1
    assert 100.0 not in x_out["val"].dropna().tolist()
    assert x_out.index.equals(y_out.index)


def test_zscore_keeps_nan_rows_and_skips_constant_col() -> None:
    # Regression test: legacy zscore dropped every row when a column was constant or had NaN.
    x = pd.DataFrame(
        {
            "constant_col": [1.0] * 12,
            "val": [10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, np.nan, 1000.0],
        }
    )
    y = pd.Series(list(range(12)), name="target")
    warnings: list[str] = []

    x_out, y_out = apply_zscore(x, y, ["constant_col", "val"], warnings)
    assert len(x_out) == 11
    assert x_out["val"].isna().sum() == 1
    assert 1000.0 not in x_out["val"].dropna().tolist()
    assert x_out.index.equals(y_out.index)
    assert any("constant_col" in w and "constant" in w for w in warnings)


def test_winsor_clips_test_at_train_bounds() -> None:
    x_train = pd.DataFrame({"x": list(range(0, 101))})
    x_test = pd.DataFrame({"x": [-500.0, 50.0, 999.0]})
    warnings: list[str] = []

    limits = fit_winsor_limits(x_train, ["x"], warnings)
    assert limits["x"] == (5.0, 95.0)
    assert warnings == []

    clipped_test = apply_winsor(x_test, limits)
    assert clipped_test["x"].tolist() == [5.0, 50.0, 95.0]
