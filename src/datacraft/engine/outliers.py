"""Outlier handling: IQR, Z-score, and Winsorize (Phase 1 skeleton).

When a column appears in multiple outlier lists, the engine applies them in
deterministic order: **IQR -> Z-score -> Winsorize**. Thresholds must be fit
on the training split in Phase 1 to avoid leakage.
"""

from __future__ import annotations

import pandas as pd


def apply_iqr(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Filter or clip outliers using training-split IQR fences."""
    raise NotImplementedError("Phase 1: apply_iqr is not implemented yet")


def apply_zscore(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
    threshold: float = 3.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply Z-score outlier handling with explicit NaN and constant-column guards.

    Columns with zero standard deviation (constant) or all-NaN values must be
    skipped cleanly with a manifest warning instead of producing NaNs or failing.
    """
    raise NotImplementedError("Phase 1: apply_zscore is not implemented yet")


def apply_winsorize(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cap extreme values using training-split quantile bounds (winsorization)."""
    raise NotImplementedError("Phase 1: apply_winsorize is not implemented yet")
