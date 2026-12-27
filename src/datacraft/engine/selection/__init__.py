"""Post-encoding feature selection dispatcher (train-split only)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from datacraft.engine.config import FeatureSelectionConfig
from datacraft.engine.selection.pso import select_features_pso
from datacraft.engine.selection.rfe import select_features_rfe
from datacraft.engine.task import TaskType


def apply_feature_selection(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    x_test: pd.DataFrame,
    fs_config: FeatureSelectionConfig,
    task: TaskType,
    warnings: list[str],
    *,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Run configured feature selection on ``x_train`` and subset both splits.

    Skips when disabled or when ``x_train.shape[1] <= 1`` (recording the reason
    in metadata). Auto-clamps ``target_count`` to the post-encoding feature count
    with a warning (fixing the legacy UI/backend mismatch). Preserves original
    column order when subsetting both splits.
    """
    n_features = int(x_train.shape[1])
    if not fs_config.enabled:
        return (
            x_train.copy(),
            x_test.copy(),
            {
                "enabled": False,
                "skipped": True,
                "reason": "disabled",
                "selected_features": list(x_train.columns),
                "selected_count": n_features,
            },
        )

    if n_features <= 1:
        warnings.append(
            f"Feature selection skipped: only {n_features} feature(s) available"
        )
        return (
            x_train.copy(),
            x_test.copy(),
            {
                "enabled": True,
                "skipped": True,
                "reason": f"insufficient features ({n_features} <= 1)",
                "selected_features": list(x_train.columns),
                "selected_count": n_features,
            },
        )

    target_k = fs_config.target_count
    if target_k > n_features:
        warnings.append(
            f"Feature selection target_count ({target_k}) exceeds available "
            f"post-encoding features ({n_features}); clamped to {n_features}"
        )
        target_k = n_features

    if fs_config.method == "rfe":
        selected_cols, metadata = select_features_rfe(
            x_train,
            y_train,
            task,
            target_count=target_k,
            step=fs_config.rfe_step,
            estimator=fs_config.rfe_estimator,
            random_state=random_state,
            warnings=warnings,
        )
    else:
        selected_cols, metadata = select_features_pso(
            x_train,
            y_train,
            task,
            method=fs_config.method,
            particles=fs_config.particles,
            iterations=fs_config.iterations,
            target_count=target_k,
            random_state=random_state,
            warnings=warnings,
        )

    selected_set = set(selected_cols)
    ordered_cols = [col for col in x_train.columns if col in selected_set]
    metadata["selected_features"] = ordered_cols
    metadata["selected_count"] = len(ordered_cols)
    return x_train[ordered_cols].copy(), x_test[ordered_cols].copy(), metadata


__all__ = ["apply_feature_selection", "select_features_pso", "select_features_rfe"]
