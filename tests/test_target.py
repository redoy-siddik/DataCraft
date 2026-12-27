"""Tests for target column transformations."""

from __future__ import annotations

import numpy as np
import pandas as pd

from datacraft.engine.target import handle_target


def test_target_log_train_fit() -> None:
    y_train = pd.Series([-2.0, 0.0, 2.0], name="price")
    y_test = pd.Series([-5.0, 2.0], name="price")
    warnings: list[str] = []

    tr_out, te_out, meta = handle_target(y_train, y_test, "log", "regression", warnings)
    # train_min=-2.0 -> shift=3.0; test -5 clipped to -2 -> log(1)=0.
    assert meta["target_log_shift"]["shift"] == 3.0
    assert np.allclose(tr_out.to_numpy(), np.log([1.0, 3.0, 5.0]))
    assert np.allclose(te_out.to_numpy(), np.log([1.0, 5.0]))
    assert any("clipped 1 test value" in w for w in warnings)


def test_target_label_unseen_minus_one_and_log_on_string_warns() -> None:
    y_train = pd.Series(["yes", "no", "yes"], name="label")
    y_test = pd.Series(["maybe", "yes"], name="label")

    label_warnings: list[str] = []
    tr_lbl, te_lbl, meta = handle_target(
        y_train, y_test, "label", "classification", label_warnings
    )
    assert set(tr_lbl.tolist()) == {0, 1}
    assert te_lbl.iloc[0] == -1
    assert "target_label_classes" in meta
    assert any("unseen" in w for w in label_warnings)

    log_warnings: list[str] = []
    tr_str, te_str, empty_meta = handle_target(
        y_train, y_test, "log", "classification", log_warnings
    )
    pd.testing.assert_series_equal(tr_str, y_train)
    pd.testing.assert_series_equal(te_str, y_test)
    assert empty_meta == {}
    assert any("numeric target" in w for w in log_warnings)
