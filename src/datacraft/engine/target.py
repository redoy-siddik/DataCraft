"""Target column transformations (none / log / label)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from datacraft.engine.config import TargetHandling
from datacraft.engine.encoding import label_encode_series
from datacraft.engine.scaling import apply_log_with_train_shift
from datacraft.engine.task import TaskType


def _is_numeric_non_bool(series: pd.Series) -> bool:
    return bool(pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series))


def handle_target(
    y_train: pd.Series,
    y_test: pd.Series,
    mode: TargetHandling,
    task: TaskType,
    warnings: list[str],
) -> tuple[pd.Series, pd.Series, dict[str, Any]]:
    """Transform train and test target series using statistics fit strictly on ``y_train``.

    - ``"none"``: passthrough copies.
    - ``"log"``: numeric targets only (else warn + skip); shares the train-fitted
      shift logic with ``datacraft.engine.scaling``.
    - ``"label"``: maps NaNs to ``"<MISSING>"`` before encoding and unseen test
      values to ``-1`` with a warning.
    """
    del task
    col_name = str(y_train.name) if y_train.name is not None else "target"

    if mode == "none":
        return y_train.copy(), y_test.copy(), {}

    if mode == "log":
        if not _is_numeric_non_bool(y_train):
            warnings.append(
                f"Target handling 'log' requires a numeric target; '{col_name}' skipped"
            )
            return y_train.copy(), y_test.copy(), {}
        if y_train.dropna().empty:
            warnings.append(
                f"Target handling 'log': training target '{col_name}' is all-NaN; skipped"
            )
            return y_train.copy(), y_test.copy(), {}

        y_train_out, y_test_out, shift_meta = apply_log_with_train_shift(
            y_train, y_test, col_name, warnings
        )
        return y_train_out, y_test_out, {"target_log_shift": shift_meta}

    # mode == "label"
    y_train_out, y_test_out, classes = label_encode_series(
        y_train, y_test, col_name, warnings
    )
    return y_train_out, y_test_out, {"target_label_classes": classes}
