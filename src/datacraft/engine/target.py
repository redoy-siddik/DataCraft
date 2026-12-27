"""Target column transformations (Phase 1 skeleton).

Supports ``none``, ``log`` (train-fit shift + log1p), and ``label`` encoding.
"""

from __future__ import annotations

import pandas as pd

from datacraft.engine.config import TargetHandling


def transform_target(
    y_train: pd.Series,
    y_test: pd.Series,
    strategy: TargetHandling,
) -> tuple[pd.Series, pd.Series]:
    """Transform train/test target series using a strategy fit only on ``y_train``."""
    raise NotImplementedError("Phase 1: transform_target is not implemented yet")
