"""Outlier handling: IQR filtering, guarded Z-score filtering, and train-fit winsorization.

When a column appears in multiple outlier lists, the pipeline applies them in
deterministic order: **IQR -> Z-score -> Winsorize**.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _is_numeric_non_bool(series: pd.Series) -> bool:
    return bool(pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series))


def apply_iqr(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    cols: list[str],
    warnings: list[str],
) -> tuple[pd.DataFrame, pd.Series]:
    """Filter ``x_train`` rows outside ``[Q1 - 1.5*IQR, Q3 + 1.5*IQR]`` and align ``y_train``.

    NaN positions are kept (consistent with ``apply_zscore``). If a column would
    remove all remaining rows, that column is skipped with a warning.
    """
    x_out = x_train.copy()
    for col in dict.fromkeys(cols):
        if col not in x_out.columns:
            warnings.append(f"IQR outlier filter: column '{col}' not found; skipped")
            continue
        if not _is_numeric_non_bool(x_out[col]):
            warnings.append(f"IQR outlier filter '{col}': non-numeric column; skipped")
            continue

        q1 = x_out[col].quantile(0.25)
        q3 = x_out[col].quantile(0.75)
        if pd.isna(q1) or pd.isna(q3):
            warnings.append(f"IQR outlier filter '{col}': column is all-NaN; skipped")
            continue

        iqr = q3 - q1
        low = q1 - 1.5 * iqr
        high = q3 + 1.5 * iqr
        mask = x_out[col].isna() | ((x_out[col] >= low) & (x_out[col] <= high))
        if not bool(mask.any()):
            warnings.append(
                f"IQR outlier filter '{col}': would remove all rows; skipped"
            )
            continue

        removed = int((~mask).sum())
        if removed > 0:
            warnings.append(f"IQR outlier filter '{col}': removed {removed} row(s)")
        x_out = x_out.loc[mask]

    return x_out, y_train.loc[x_out.index].copy()


def apply_zscore(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    cols: list[str],
    warnings: list[str],
    threshold: float = 3.0,
) -> tuple[pd.DataFrame, pd.Series]:
    """Drop training rows where ``|z| >= threshold`` while guarding constant and NaN columns.

    Fixes the legacy bug where NaNs or constant columns dropped all rows:
    - All-NaN or constant (``std == 0`` / ``nunique <= 1``) columns are skipped with a warning.
    - NaN positions are **kept** (never dropped for being NaN).
    - If filtering a column would remove all rows, that column is skipped with a warning.
    """
    x_out = x_train.copy()
    for col in dict.fromkeys(cols):
        if col not in x_out.columns:
            warnings.append(f"Z-score outlier filter: column '{col}' not found; skipped")
            continue
        if not _is_numeric_non_bool(x_out[col]):
            warnings.append(f"Z-score outlier filter '{col}': non-numeric column; skipped")
            continue

        non_null = x_out[col].dropna()
        if non_null.empty:
            warnings.append(f"Z-score outlier filter '{col}': column is all-NaN; skipped")
            continue

        std = float(non_null.std(ddof=0))
        if int(non_null.nunique()) <= 1 or std == 0.0 or not np.isfinite(std):
            warnings.append(
                f"Z-score outlier filter '{col}': constant column (std=0); skipped"
            )
            continue

        mean = float(non_null.mean())
        z_abs = (x_out[col] - mean).abs() / std
        mask = x_out[col].isna() | (z_abs < threshold)
        if not bool(mask.any()):
            warnings.append(
                f"Z-score outlier filter '{col}': would remove all rows; skipped"
            )
            continue

        removed = int((~mask).sum())
        if removed > 0:
            warnings.append(f"Z-score outlier filter '{col}': removed {removed} row(s)")
        x_out = x_out.loc[mask]

    return x_out, y_train.loc[x_out.index].copy()


def fit_winsor_limits(
    x_train: pd.DataFrame,
    cols: list[str],
    warnings: list[str],
) -> dict[str, tuple[float, float]]:
    """Compute 5th/95th percentile winsorization bounds strictly on ``x_train``."""
    limits: dict[str, tuple[float, float]] = {}
    for col in dict.fromkeys(cols):
        if col not in x_train.columns:
            warnings.append(f"Winsorize: column '{col}' not found; skipped")
            continue
        if not _is_numeric_non_bool(x_train[col]):
            warnings.append(f"Winsorize '{col}': non-numeric column; skipped")
            continue
        if x_train[col].dropna().empty:
            warnings.append(f"Winsorize '{col}': column is all-NaN; skipped")
            continue

        low = float(x_train[col].quantile(0.05))
        high = float(x_train[col].quantile(0.95))
        limits[col] = (low, high)
    return limits


def apply_winsor(
    x: pd.DataFrame,
    limits: dict[str, tuple[float, float]],
) -> pd.DataFrame:
    """Clip columns in ``x`` using pre-fitted training-split ``limits``."""
    out = x.copy()
    for col, (low, high) in limits.items():
        if col in out.columns:
            out[col] = out[col].clip(lower=low, upper=high)
    return out
