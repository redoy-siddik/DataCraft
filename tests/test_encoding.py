"""Tests for one-hot and label encoding."""

from __future__ import annotations

import numpy as np
import pandas as pd

from datacraft.engine.encoding import (
    MISSING_SENTINEL,
    encode_label,
    encode_onehot,
    label_encode_series,
)


def test_onehot_unseen_category_gives_all_zero_row_and_warning() -> None:
    x_train = pd.DataFrame({"color": ["red", "blue", "red"], "num": [1, 2, 3]})
    x_test = pd.DataFrame({"color": ["red", "green"], "num": [4, 5]})
    warnings: list[str] = []

    tr_enc, te_enc = encode_onehot(x_train, x_test, ["color"], warnings)
    assert list(te_enc.columns) == list(tr_enc.columns)
    assert te_enc.loc[1, ["color_blue", "color_red"]].tolist() == [0, 0]
    assert tr_enc["color_red"].dtype == np.int8
    assert te_enc["color_red"].dtype == np.int8
    assert any("unseen" in w and "color" in w for w in warnings)


def test_label_encoding_unseen_minus_one_and_missing_sentinel() -> None:
    train_s = pd.Series(["apple", None, "banana", "apple"], name="fruit")
    test_s = pd.Series([None, "cherry", "banana"], name="fruit")
    warnings: list[str] = []

    tr_codes, te_codes, classes = label_encode_series(train_s, test_s, "fruit", warnings)
    assert MISSING_SENTINEL in classes
    assert "nan" not in classes
    missing_code = classes.index(MISSING_SENTINEL)
    assert tr_codes.iloc[1] == missing_code
    assert te_codes.iloc[0] == missing_code
    assert te_codes.iloc[1] == -1
    assert any("unseen" in w and "-1" in w for w in warnings)

    # DataFrame wrapper.
    df_warnings: list[str] = []
    tr_df, te_df = encode_label(
        pd.DataFrame({"fruit": train_s}),
        pd.DataFrame({"fruit": test_s}),
        ["fruit", "absent"],
        df_warnings,
    )
    assert tr_df["fruit"].equals(tr_codes)
    assert te_df["fruit"].equals(te_codes)
    assert any("absent" in w for w in df_warnings)
