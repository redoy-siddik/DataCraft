"""Recursive Feature Elimination (RFE) selection (Phase 1 skeleton)."""

from __future__ import annotations

import pandas as pd

from datacraft.engine.config import RfeEstimator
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
) -> list[str]:
    """Select feature names using RFE on the training split.

    Phase 1 must auto-clamp ``target_count`` to ``x_train.shape[1]`` and record
    a manifest warning when clamped.
    """
    raise NotImplementedError("Phase 1: select_features_rfe is not implemented yet")
