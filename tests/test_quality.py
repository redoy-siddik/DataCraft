"""Tests for data quality operations."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from datacraft.engine.io import read_dataset
from datacraft.engine.quality import (
    apply_case_normalization,
    apply_missing_values,
    remove_duplicates,
)


def test_missing_value_strategies_and_guards() -> None:
    df = pd.DataFrame(
        {
            "num_mean": [1.0, 3.0, np.nan, 5.0],
            "num_med": [1.0, 100.0, np.nan, 3.0],
            "num_flag": [10.0, np.nan, 30.0, 40.0],
            "num_del": [1.0, 2.0, 3.0, np.nan],
            "cat": ["a", "a", np.nan, "b"],
            "all_nan": [np.nan, np.nan, np.nan, np.nan],
        }
    )
    warnings: list[str] = []
    out = apply_missing_values(
        df,
        {
            "num_mean": "mean",
            "num_med": "median",
            "num_flag": "flag",
            "cat": "mode",
            "all_nan": "mode",
            "missing_col": "mean",
        },
        warnings,
    )
    assert out["num_mean"].iloc[2] == 3.0
    assert out["num_med"].iloc[2] == 3.0
    # flag leaves original NaN in place and adds int8 indicator column.
    assert pd.isna(out["num_flag"].iloc[1])
    assert "num_flag_missing_flag" in out.columns
    assert out["num_flag_missing_flag"].dtype == np.int8
    assert out["num_flag_missing_flag"].tolist() == [0, 1, 0, 0]
    assert out["cat"].iloc[2] == "a"
    assert any("all_nan" in w for w in warnings)
    assert any("missing_col" in w for w in warnings)

    # mean on categorical warns and skips.
    cat_warnings: list[str] = []
    out_cat = apply_missing_values(df, {"cat": "mean"}, cat_warnings)
    assert pd.isna(out_cat["cat"].iloc[2])
    assert any("numeric" in w for w in cat_warnings)

    # delete drops only rows where specified column is NaN.
    del_warnings: list[str] = []
    out_del = apply_missing_values(df, {"num_del": "delete"}, del_warnings)
    assert len(out_del) == 3
    assert del_warnings


def test_dedup_messy_fixture_and_case_preserves_nan(fixtures_dir: Path) -> None:
    df = read_dataset(fixtures_dir / "messy_classification.csv")
    assert len(df) == 10

    warnings: list[str] = []
    deduped = remove_duplicates(df, warnings)
    assert len(deduped) == 9
    assert any("1 duplicate" in w for w in warnings)

    case_warnings: list[str] = []
    normalized = apply_case_normalization(
        deduped,
        {"city": "lower", "income": "upper"},
        case_warnings,
    )
    assert normalized["city"].isna().sum() == 1
    assert normalized["city"].dropna().tolist() == [
        c.lower() for c in deduped["city"].dropna().tolist()
    ]
    assert any("income" in w for w in case_warnings)
