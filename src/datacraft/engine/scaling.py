"""Numeric feature scaling and train-fit log transforms.

All scalers and log shift parameters are fit strictly on the training split and
applied to both train and test splits, eliminating the legacy per-split log shift
leakage.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler, StandardScaler


def _is_numeric_non_bool(series: pd.Series) -> bool:
    return bool(pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series))


def _valid_numeric_cols(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    cols: list[str],
    warnings: list[str],
    label: str,
) -> list[str]:
    valid: list[str] = []
    for col in dict.fromkeys(cols):
        if col not in x_train.columns:
            warnings.append(f"{label}: column '{col}' not found (may have been encoded); skipped")
            continue
        if col not in x_test.columns:
            warnings.append(f"{label}: column '{col}' missing from test split; skipped")
            continue
        if not _is_numeric_non_bool(x_train[col]):
            warnings.append(f"{label} '{col}': non-numeric column; skipped")
            continue
        valid.append(col)
    return valid


def scale_minmax(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    cols: list[str],
    warnings: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit ``MinMaxScaler`` on ``x_train`` and transform both splits."""
    train_out = x_train.copy()
    test_out = x_test.copy()
    valid_cols = _valid_numeric_cols(train_out, test_out, cols, warnings, "MinMax scaling")
    if not valid_cols:
        return train_out, test_out

    scaler = MinMaxScaler()
    train_scaled = scaler.fit_transform(train_out[valid_cols].astype("float64"))
    test_scaled = scaler.transform(test_out[valid_cols].astype("float64"))

    for idx, col in enumerate(valid_cols):
        train_out[col] = train_scaled[:, idx]
        test_out[col] = test_scaled[:, idx]

    return train_out, test_out


def scale_standard(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    cols: list[str],
    warnings: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit ``StandardScaler`` on ``x_train`` and transform both splits."""
    train_out = x_train.copy()
    test_out = x_test.copy()
    valid_cols = _valid_numeric_cols(train_out, test_out, cols, warnings, "Standard scaling")
    if not valid_cols:
        return train_out, test_out

    scaler = StandardScaler()
    train_scaled = scaler.fit_transform(train_out[valid_cols].astype("float64"))
    test_scaled = scaler.transform(test_out[valid_cols].astype("float64"))

    for idx, col in enumerate(valid_cols):
        train_out[col] = train_scaled[:, idx]
        test_out[col] = test_scaled[:, idx]

    return train_out, test_out


def apply_log_with_train_shift(
    train_s: pd.Series,
    test_s: pd.Series,
    col_name: str,
    warnings: list[str],
) -> tuple[pd.Series, pd.Series, dict[str, float | int]]:
    """Apply natural log using ONE train-fitted shift ``max(0.0, 1.0 - train_min)``.

    Test values below ``train_min`` are clipped up to ``train_min`` before adding
    the shift, and a warning records how many values were clipped. NaN positions
    are preserved in both splits.
    """
    train_min = float(train_s.dropna().min())
    shift = max(0.0, 1.0 - train_min)

    below_mask = test_s.notna() & (test_s < train_min)
    clipped_count = int(below_mask.sum())
    if clipped_count > 0:
        warnings.append(
            f"Log transform '{col_name}': clipped {clipped_count} test value(s) "
            f"below train_min ({train_min}) before applying shift {shift}"
        )

    train_f = train_s.astype("float64")
    test_f = test_s.where(~below_mask, train_min).astype("float64")

    train_logged = pd.Series(
        np.log(train_f.to_numpy(dtype=float) + shift),
        index=train_s.index,
        name=train_s.name,
        dtype="float64",
    )
    test_logged = pd.Series(
        np.log(test_f.to_numpy(dtype=float) + shift),
        index=test_s.index,
        name=test_s.name,
        dtype="float64",
    )

    meta: dict[str, float | int] = {
        "train_min": train_min,
        "shift": shift,
        "test_clipped_count": clipped_count,
    }
    return train_logged, test_logged, meta


def log_transform(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    cols: list[str],
    warnings: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, dict[str, float | int]]]:
    """Log-transform ``cols`` using a single train-fitted shift per column.

    Returns ``(x_train_out, x_test_out, shifts_metadata)``.
    """
    train_out = x_train.copy()
    test_out = x_test.copy()
    shifts: dict[str, dict[str, float | int]] = {}

    valid_cols = _valid_numeric_cols(train_out, test_out, cols, warnings, "Log transform")
    for col in valid_cols:
        if train_out[col].dropna().empty:
            warnings.append(f"Log transform '{col}': training column is all-NaN; skipped")
            continue
        train_logged, test_logged, meta = apply_log_with_train_shift(
            train_out[col], test_out[col], col, warnings
        )
        train_out[col] = train_logged
        test_out[col] = test_logged
        shifts[col] = meta

    return train_out, test_out, shifts
