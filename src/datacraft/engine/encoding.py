"""Categorical feature encoding (fit on train, transform test)."""

from __future__ import annotations

import pandas as pd
from sklearn.preprocessing import LabelEncoder

MISSING_SENTINEL = "<MISSING>"


def encode_onehot(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    cols: list[str],
    warnings: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One-hot encode ``cols`` on ``x_train`` and reindex ``x_test`` to train columns.

    Uses ``dtype="int8"`` and ``drop_first=False``. Unseen categories in
    ``x_test`` produce all-zero dummy rows and append a warning. Missing column
    names append a warning and are skipped.
    """
    valid_cols: list[str] = []
    for col in dict.fromkeys(cols):
        if col not in x_train.columns:
            warnings.append(f"One-hot encoding: column '{col}' not found; skipped")
            continue
        valid_cols.append(col)

    if not valid_cols:
        return x_train.copy(), x_test.copy()

    for col in valid_cols:
        train_cats = set(x_train[col].dropna().unique())
        test_cats = set(x_test[col].dropna().unique()) if col in x_test.columns else set()
        unseen = sorted(test_cats - train_cats, key=str)
        if unseen:
            warnings.append(
                f"One-hot encoding '{col}': {len(unseen)} unseen test category(ies) "
                f"ignored (all-zero row): {unseen}"
            )

    train_enc = pd.get_dummies(x_train, columns=valid_cols, drop_first=False, dtype="int8")
    test_enc = pd.get_dummies(x_test, columns=valid_cols, drop_first=False, dtype="int8")
    test_enc = test_enc.reindex(columns=train_enc.columns, fill_value=0)

    new_dummy_cols = [c for c in train_enc.columns if c not in x_train.columns]
    for dcol in new_dummy_cols:
        test_enc[dcol] = test_enc[dcol].astype("int8")

    return train_enc, test_enc


def label_encode_series(
    train_s: pd.Series,
    test_s: pd.Series,
    col_name: str,
    warnings: list[str],
) -> tuple[pd.Series, pd.Series, list[str]]:
    """Label-encode a train/test series pair using an explicit missing sentinel.

    Missing values are replaced with ``"<MISSING>"`` **before** casting to ``str``
    so they never become the literal string ``"nan"``. Unseen test values map to
    ``-1`` and emit a warning.
    """
    train_vals = train_s.where(train_s.notna(), MISSING_SENTINEL).astype(str)
    test_vals = test_s.where(test_s.notna(), MISSING_SENTINEL).astype(str)

    encoder = LabelEncoder()
    train_codes = encoder.fit_transform(train_vals)
    classes = [str(cls) for cls in encoder.classes_]
    lookup = {cls: idx for idx, cls in enumerate(classes)}

    test_codes: list[int] = []
    unseen_count = 0
    for val in test_vals:
        code = lookup.get(val)
        if code is None:
            test_codes.append(-1)
            unseen_count += 1
        else:
            test_codes.append(code)

    if unseen_count > 0:
        warnings.append(
            f"Label encoding '{col_name}': {unseen_count} unseen test value(s) mapped to -1"
        )

    return (
        pd.Series(train_codes, index=train_s.index, name=train_s.name, dtype="int64"),
        pd.Series(test_codes, index=test_s.index, name=test_s.name, dtype="int64"),
        classes,
    )


def encode_label(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    cols: list[str],
    warnings: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Label-encode ``cols`` fit strictly on ``x_train`` with ``<MISSING>`` sentinel.

    Unseen categories in ``x_test`` map to ``-1`` with a warning. Missing column
    names emit a warning and are skipped.
    """
    train_out = x_train.copy()
    test_out = x_test.copy()

    for col in dict.fromkeys(cols):
        if col not in train_out.columns:
            warnings.append(f"Label encoding: column '{col}' not found; skipped")
            continue
        if col not in test_out.columns:
            warnings.append(f"Label encoding: column '{col}' missing from test split; skipped")
            continue
        train_enc, test_enc, _ = label_encode_series(
            train_out[col], test_out[col], col, warnings
        )
        train_out[col] = train_enc
        test_out[col] = test_enc

    return train_out, test_out
