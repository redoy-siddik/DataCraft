"""Recursive Feature Elimination (RFE) selection (train-split only)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.feature_selection import RFE
from sklearn.linear_model import LinearRegression, LogisticRegression

from datacraft.engine.config import RfeEstimator
from datacraft.engine.selection.pso import fitness_score
from datacraft.engine.task import TaskType


def select_features_rfe(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    task: TaskType,
    *,
    target_count: int = 10,
    step: int = 1,
    estimator: RfeEstimator = "rf",
    random_state: int = 42,
    warnings: list[str] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Select features using scikit-learn RFE on ``x_train``.

    Clamps ``target_count`` and ``step`` to ``[1, n_features]``, fits on a
    ``fillna(0)`` copy (with one warning if NaNs exist), and falls back to the
    first ``k`` features with score ``-1.0`` and a warning if RFE fitting fails.
    """
    n_features = x_train.shape[1]
    target_k = max(1, min(int(target_count), n_features))
    clamped_step = max(1, min(int(step), n_features))

    if x_train.isna().any().any():
        if warnings is not None:
            warnings.append(
                "RFE feature selection: NaN values filled with 0 for fitting/scoring copy"
            )
        x_clean = x_train.fillna(0)
    else:
        x_clean = x_train

    if task == "classification":
        est: Any = (
            LogisticRegression(max_iter=500, random_state=random_state)
            if estimator == "linear"
            else RandomForestClassifier(n_estimators=30, random_state=random_state, n_jobs=-1)
        )
    else:
        est = (
            LinearRegression()
            if estimator == "linear"
            else RandomForestRegressor(n_estimators=30, random_state=random_state, n_jobs=-1)
        )

    try:
        rfe = RFE(estimator=est, n_features_to_select=target_k, step=clamped_step)
        rfe.fit(x_clean, y_train.to_numpy())
        mask = np.asarray(rfe.support_, dtype=bool)
        ranking = [int(r) for r in rfe.ranking_]
        score = fitness_score(x_clean, y_train, mask, task, random_state)
    except Exception as exc:
        if warnings is not None:
            warnings.append(
                f"RFE fitting failed ({exc}); falling back to first {target_k} features"
            )
        mask = np.zeros(n_features, dtype=bool)
        mask[:target_k] = True
        ranking = list(range(1, n_features + 1))
        score = -1.0

    selected_cols = list(x_train.columns[mask])
    if not selected_cols:
        selected_cols = list(x_train.columns[:target_k])

    metadata: dict[str, Any] = {
        "enabled": True,
        "skipped": False,
        "method": "rfe",
        "target_count": int(target_k),
        "rfe_step": int(clamped_step),
        "rfe_estimator": estimator,
        "random_state": int(random_state),
        "selected_features": selected_cols,
        "selected_count": len(selected_cols),
        "ranking": ranking,
        "support_mask": [bool(v) for v in mask],
        "best_score": round(float(score), 6),
    }
    return selected_cols, metadata
