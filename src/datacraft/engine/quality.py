"""Data quality operations: missing values, duplicates, case normalization (Phase 1 skeleton)."""

from __future__ import annotations

import pandas as pd

from datacraft.engine.config import CaseStrategy, MissingStrategy


def handle_missing_values(
    df: pd.DataFrame,
    strategies: dict[str, MissingStrategy],
) -> pd.DataFrame:
    """Apply per-column missing-value strategies (none/delete/flag/mean/median/mode).

    Statistical imputers (mean, median, mode) must be fit on the training split
    only in Phase 1 to prevent target/data leakage.
    """
    raise NotImplementedError("Phase 1: handle_missing_values is not implemented yet")


def drop_duplicate_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Remove duplicate rows while preserving deterministic row order."""
    raise NotImplementedError("Phase 1: drop_duplicate_rows is not implemented yet")


def normalize_case(
    df: pd.DataFrame,
    strategies: dict[str, CaseStrategy],
) -> pd.DataFrame:
    """Normalize string casing (none/upper/lower) on configured text columns."""
    raise NotImplementedError("Phase 1: normalize_case is not implemented yet")
