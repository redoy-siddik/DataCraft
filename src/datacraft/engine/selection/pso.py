"""Particle Swarm Optimization (PSO) feature selection (Phase 1 skeleton)."""

from __future__ import annotations

import pandas as pd

from datacraft.engine.task import TaskType


def select_features_pso(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    task: TaskType,
    *,
    method: str = "hybrid",
    particles: int = 20,
    iterations: int = 30,
    target_count: int = 10,
    random_state: int = 42,
) -> list[str]:
    """Select feature names using standard or hybrid PSO on the training split.

    Phase 1 must auto-clamp ``target_count`` to ``x_train.shape[1]`` and record
    a manifest warning when clamped.
    """
    raise NotImplementedError("Phase 1: select_features_pso is not implemented yet")
