"""Particle Swarm Optimization (PSO) feature selection (train-split only)."""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.feature_selection import mutual_info_classif, mutual_info_regression
from sklearn.model_selection import cross_val_score

from datacraft.engine.task import TaskType

PsoMethod = Literal["hybrid", "standard"]


def fitness_score(
    x_clean: pd.DataFrame,
    y_train: pd.Series,
    selected_mask: np.ndarray,
    task: TaskType,
    random_state: int,
) -> float:
    """Compute 3-fold CV RandomForest fitness score for a boolean feature mask."""
    cols = np.where(selected_mask)[0]
    if len(cols) == 0:
        return -1.0

    x_sel = x_clean.iloc[:, cols]
    y_arr = y_train.to_numpy()
    try:
        if task == "classification":
            model = RandomForestClassifier(
                n_estimators=30,
                random_state=random_state,
                n_jobs=-1,
            )
            scoring = "accuracy"
        else:
            model = RandomForestRegressor(
                n_estimators=30,
                random_state=random_state,
                n_jobs=-1,
            )
            scoring = "r2"
        scores = cross_val_score(model, x_sel, y_arr, cv=3, scoring=scoring, n_jobs=-1)
        return float(np.mean(scores))
    except Exception:
        return -1.0


def _mutual_info_scores(
    x_clean: pd.DataFrame,
    y_train: pd.Series,
    task: TaskType,
    random_state: int,
) -> np.ndarray:
    y_arr = y_train.to_numpy()
    try:
        if task == "classification":
            return mutual_info_classif(x_clean, y_arr, random_state=random_state)
        return mutual_info_regression(x_clean, y_arr, random_state=random_state)
    except Exception:
        return np.ones(x_clean.shape[1], dtype=float)


def _mask_from_topk(scores: np.ndarray, k: int, n_features: int) -> np.ndarray:
    clamped_k = max(1, min(k, n_features))
    top_idx = np.argsort(scores)[::-1][:clamped_k]
    mask = np.zeros(n_features, dtype=bool)
    mask[top_idx] = True
    return mask


def select_features_pso(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    task: TaskType,
    *,
    method: PsoMethod = "hybrid",
    particles: int = 20,
    iterations: int = 30,
    target_count: int = 10,
    random_state: int = 42,
    warnings: list[str] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Select features using deterministic standard or hybrid PSO on ``x_train``.

    Faithfully ports the legacy PSO dynamics (``w=0.7, c1=c2=1.5`` and hybrid
    guidance ``0.6*position + 0.4*(MI/(MI.max()+1e-9))``), seeded from
    ``random_state``. Unlike legacy, scores on a ``fillna(0)`` copy and emits
    a single warning when NaNs are present rather than silently returning ``-1``.
    """
    n_features = x_train.shape[1]
    target_k = max(1, min(int(target_count), n_features))

    if x_train.isna().any().any():
        if warnings is not None:
            warnings.append(
                f"PSO feature selection ({method}): NaN values filled with 0 for scoring copy"
            )
        x_clean = x_train.fillna(0)
    else:
        x_clean = x_train

    mi_scores = (
        _mutual_info_scores(x_clean, y_train, task, random_state)
        if method == "hybrid"
        else None
    )

    rng = np.random.default_rng(random_state)
    positions = rng.uniform(0.0, 1.0, (particles, n_features))
    velocities = rng.uniform(-0.1, 0.1, (particles, n_features))
    pbest_pos = positions.copy()
    pbest_scores = np.full(particles, -np.inf)
    gbest_pos = positions[0].copy()
    gbest_score = -np.inf

    w, c1, c2 = 0.7, 1.5, 1.5

    for _ in range(iterations):
        for i in range(particles):
            if method == "hybrid" and mi_scores is not None:
                guidance = 0.6 * positions[i] + 0.4 * (mi_scores / (mi_scores.max() + 1e-9))
                mask = _mask_from_topk(guidance, target_k, n_features)
            else:
                mask = _mask_from_topk(positions[i], target_k, n_features)

            score = fitness_score(x_clean, y_train, mask, task, random_state)
            if score > pbest_scores[i]:
                pbest_scores[i] = score
                pbest_pos[i] = positions[i].copy()
            if score > gbest_score:
                gbest_score = score
                gbest_pos = positions[i].copy()

        r1, r2 = rng.random((2, particles, n_features))
        velocities = (
            w * velocities
            + c1 * r1 * (pbest_pos - positions)
            + c2 * r2 * (gbest_pos - positions)
        )
        positions = np.clip(positions + velocities, 0.0, 1.0)

    if method == "hybrid" and mi_scores is not None:
        final_guidance = 0.6 * gbest_pos + 0.4 * (mi_scores / (mi_scores.max() + 1e-9))
        best_mask = _mask_from_topk(final_guidance, target_k, n_features)
    else:
        best_mask = _mask_from_topk(gbest_pos, target_k, n_features)

    selected_cols = list(x_train.columns[best_mask])
    if not selected_cols:
        selected_cols = list(x_train.columns[:target_k])

    metadata: dict[str, Any] = {
        "enabled": True,
        "skipped": False,
        "method": method,
        "particles": int(particles),
        "iterations": int(iterations),
        "target_count": int(target_k),
        "random_state": int(random_state),
        "selected_features": selected_cols,
        "selected_count": len(selected_cols),
        "best_score": round(float(gbest_score), 6),
    }
    return selected_cols, metadata
