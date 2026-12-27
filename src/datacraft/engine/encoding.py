"""Categorical feature encoding (Phase 1 skeleton).

All encoders are fit strictly on the training split to prevent leakage.
"""

from __future__ import annotations

import pandas as pd


def fit_transform_onehot(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One-hot encode ``columns`` using train-fit categories and reindexing.

    The test frame is reindexed to the exact columns learned from ``train_df``
    (filling unseen categories with zeros and missing train categories with 0).
    """
    raise NotImplementedError("Phase 1: fit_transform_onehot is not implemented yet")


def fit_transform_label(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Label-encode ``columns`` with train-fit vocabulary.

    Unseen categories in ``test_df`` map to ``-1`` instead of raising or leaking
    vocabulary. Phase 1 must enforce an explicit, consistent NaN policy rather
    than silently assigning NaNs a category code.
    """
    raise NotImplementedError("Phase 1: fit_transform_label is not implemented yet")
