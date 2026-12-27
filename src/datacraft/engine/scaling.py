"""Numeric feature scaling and log transforms (Phase 1 skeleton).

Phase 1 fix: **ALL** scalers and transforms (min-max, standard, and log shift
parameters) MUST be fit exclusively on the training split and applied to the
test split. This eliminates the legacy full-dataset fit leakage before splitting.
"""

from __future__ import annotations

import pandas as pd


def fit_transform_minmax(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit min-max scaler on ``train_df`` and transform both train and test splits."""
    raise NotImplementedError("Phase 1: fit_transform_minmax is not implemented yet")


def fit_transform_standard(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit standard scaler on ``train_df`` and transform both train and test splits."""
    raise NotImplementedError("Phase 1: fit_transform_standard is not implemented yet")


def fit_transform_log(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit non-negativity shift (if required) on ``train_df`` and apply log1p to both splits."""
    raise NotImplementedError("Phase 1: fit_transform_log is not implemented yet")
