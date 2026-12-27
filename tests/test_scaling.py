"""Tests for train-fit minmax, standard, and log scaling."""

from __future__ import annotations

import numpy as np
import pandas as pd

from datacraft.engine.scaling import log_transform, scale_minmax, scale_standard


def test_minmax_and_standard_use_train_statistics() -> None:
    x_train = pd.DataFrame({"a": [0.0, 10.0], "b": [10.0, 20.0]})
    x_test = pd.DataFrame({"a": [5.0, 20.0], "b": [15.0, 25.0]})
    warnings: list[str] = []

    mm_tr, mm_te = scale_minmax(x_train, x_test, ["a"], warnings)
    assert np.allclose(mm_tr["a"].to_numpy(), [0.0, 1.0])
    # Scaled using train min=0, max=10 -> 5->0.5, 20->2.0.
    assert np.allclose(mm_te["a"].to_numpy(), [0.5, 2.0])

    std_tr, std_te = scale_standard(mm_tr, mm_te, ["b"], warnings)
    # Train mean=15, std=5 -> 10->-1, 20->1; test 15->0, 25->2.
    assert np.allclose(std_tr["b"].to_numpy(), [-1.0, 1.0])
    assert np.allclose(std_te["b"].to_numpy(), [0.0, 2.0])
    assert warnings == []


def test_log_transform_uses_single_train_shift_and_clips_test() -> None:
    x_train = pd.DataFrame({"v": [-4.0, 1.0, 6.0, np.nan]})
    x_test = pd.DataFrame({"v": [-10.0, 1.0, np.nan]})
    warnings: list[str] = []

    tr_out, te_out, shifts = log_transform(x_train, x_test, ["v"], warnings)
    # train_min = -4.0 -> shift = 1.0 - (-4.0) = 5.0
    assert shifts["v"]["train_min"] == -4.0
    assert shifts["v"]["shift"] == 5.0
    assert shifts["v"]["test_clipped_count"] == 1

    # Train: log(-4+5)=log(1)=0, log(1+5)=log(6), log(6+5)=log(11), NaN preserved.
    assert np.allclose(tr_out["v"].iloc[:3].to_numpy(), np.log([1.0, 6.0, 11.0]))
    assert pd.isna(tr_out["v"].iloc[3])

    # Test: -10 clipped up to train_min=-4 -> log(1)=0, 1 -> log(6), NaN preserved.
    assert np.allclose(te_out["v"].iloc[:2].to_numpy(), np.log([1.0, 6.0]))
    assert pd.isna(te_out["v"].iloc[2])
    assert any("clipped 1 test value" in w for w in warnings)
