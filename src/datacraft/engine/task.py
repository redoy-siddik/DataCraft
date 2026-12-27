"""Target task-type detection."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

TaskType = Literal["classification", "regression"]

_MAX_CLASSIFICATION_UNIQUE = 20


def detect_task(y: pd.Series) -> TaskType:
    """Infer whether ``y`` represents a classification or regression target.

    Rules (replacing the legacy ``nunique <= 20`` heuristic):
    - Boolean or non-numeric targets -> ``"classification"``.
    - Numeric targets -> ``"classification"`` **only if** all non-null values
      are finite and integer-valued **and** ``nunique() <= 20``; otherwise
      ``"regression"``.
    """
    if pd.api.types.is_bool_dtype(y) or not pd.api.types.is_numeric_dtype(y):
        return "classification"

    non_null = y.dropna()
    if non_null.empty:
        return "regression"

    if pd.api.types.is_integer_dtype(y):
        all_integer_valued = True
    else:
        arr = non_null.to_numpy(dtype=float)
        all_integer_valued = bool(np.isfinite(arr).all() and np.all(arr == np.floor(arr)))

    if all_integer_valued and int(non_null.nunique()) <= _MAX_CLASSIFICATION_UNIQUE:
        return "classification"
    return "regression"
