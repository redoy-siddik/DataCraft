"""Target task-type detection (Phase 1 skeleton)."""

from __future__ import annotations

from typing import Literal

import pandas as pd

TaskType = Literal["classification", "regression"]


def detect_task(y: pd.Series) -> TaskType:
    """Infer whether ``y`` represents a classification or regression target.

    Phase 1 fix: replace the legacy ``nunique <= 20`` heuristic with a proper
    dtype/cardinality/integrality check so continuous float targets with few
    distinct values and discrete integer classes are handled accurately.
    """
    raise NotImplementedError("Phase 1: detect_task is not implemented yet")
