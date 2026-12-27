"""Tests for PSO and RFE feature selection."""

from __future__ import annotations

import numpy as np
import pandas as pd

from datacraft.engine.config import FeatureSelectionConfig
from datacraft.engine.selection import apply_feature_selection


def _make_selection_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(7)
    x_train = pd.DataFrame(
        {
            "f1": rng.normal(0, 1, 24),
            "f2": rng.normal(0, 1, 24),
            "f3": rng.normal(0, 1, 24),
            "f4": rng.normal(0, 1, 24),
        }
    )
    y_train = pd.Series((x_train["f1"] + x_train["f2"] > 0).astype(int), name="target")
    x_test = x_train.iloc[:6].copy()
    return x_train, x_test, y_train


def test_pso_deterministic_and_target_count_clamped() -> None:
    x_train, x_test, y_train = _make_selection_data()
    fs_cfg = FeatureSelectionConfig(
        enabled=True,
        method="hybrid",
        particles=5,
        iterations=5,
        target_count=10,  # exceeds d=4 -> must auto-clamp with warning
    )

    warnings_1: list[str] = []
    tr_1, te_1, meta_1 = apply_feature_selection(
        x_train, y_train, x_test, fs_cfg, "classification", warnings_1, random_state=42
    )
    warnings_2: list[str] = []
    tr_2, _, meta_2 = apply_feature_selection(
        x_train, y_train, x_test, fs_cfg, "classification", warnings_2, random_state=42
    )

    assert list(tr_1.columns) == list(tr_2.columns)
    assert list(te_1.columns) == list(tr_1.columns)
    assert len(tr_1.columns) == 4
    assert meta_1["selected_features"] == meta_2["selected_features"]
    assert any("clamped to 4" in w for w in warnings_1)


def test_rfe_returns_ranking_and_preserves_order() -> None:
    x_train, x_test, y_train = _make_selection_data()
    fs_cfg = FeatureSelectionConfig(
        enabled=True,
        method="rfe",
        target_count=2,
        rfe_step=1,
        rfe_estimator="linear",
    )
    warnings: list[str] = []
    tr_out, te_out, meta = apply_feature_selection(
        x_train, y_train, x_test, fs_cfg, "classification", warnings, random_state=42
    )
    assert tr_out.shape[1] == 2
    assert list(te_out.columns) == list(tr_out.columns)
    assert "ranking" in meta
    assert len(meta["ranking"]) == 4
    # Selected columns stay in original frame order.
    expected_order = [c for c in x_train.columns if c in set(tr_out.columns)]
    assert list(tr_out.columns) == expected_order


def test_selection_disabled_and_single_feature_skip_metadata() -> None:
    x_train, x_test, y_train = _make_selection_data()
    w1: list[str] = []
    _, _, meta_off = apply_feature_selection(
        x_train,
        y_train,
        x_test,
        FeatureSelectionConfig(enabled=False),
        "classification",
        w1,
    )
    assert meta_off["skipped"] is True
    assert "disabled" in meta_off["reason"]

    w2: list[str] = []
    _, _, meta_one = apply_feature_selection(
        x_train[["f1"]],
        y_train,
        x_test[["f1"]],
        FeatureSelectionConfig(enabled=True, method="hybrid", particles=5, iterations=5),
        "classification",
        w2,
    )
    assert meta_one["skipped"] is True
    assert any("skipped" in w for w in w2)
