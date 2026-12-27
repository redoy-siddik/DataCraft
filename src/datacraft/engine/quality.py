"""Data quality operations: missing values, duplicates, and case normalization."""

from __future__ import annotations

import pandas as pd

from datacraft.engine.config import CaseStrategy, MissingStrategy


def _is_numeric_non_bool(series: pd.Series) -> bool:
    return bool(pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series))


def apply_missing_values(
    df: pd.DataFrame,
    mapping: dict[str, MissingStrategy],
    warnings: list[str],
) -> pd.DataFrame:
    """Apply per-column missing-value strategies on a copy of ``df``.

    Strategies:
    - ``"none"``: leave unchanged.
    - ``"delete"``: drop rows where the column is NaN.
    - ``"flag"``: add ``"{col}_missing_flag"`` (``int8``, 1 where NaN) **without**
      imputing the column; the final ML-readiness gate will reject remaining NaNs
      unless another strategy is chosen.
    - ``"mean"`` / ``"median"``: numeric non-boolean columns only; otherwise warn + skip.
    - ``"mode"``: guards against all-NaN / empty series.
    - Unknown columns: warn + skip.
    """
    out = df.copy()
    for col in dict.fromkeys(mapping):
        action = mapping[col]
        if action == "none":
            continue
        if col not in out.columns:
            warnings.append(f"Missing values: column '{col}' not found; skipped")
            continue

        if action == "delete":
            before = len(out)
            out = out.dropna(subset=[col])
            dropped = before - len(out)
            if dropped > 0:
                warnings.append(f"Missing values '{col}': deleted {dropped} row(s) with NaN")
        elif action == "flag":
            out[f"{col}_missing_flag"] = out[col].isna().astype("int8")
        elif action == "mean":
            if not _is_numeric_non_bool(out[col]):
                warnings.append(
                    f"Missing values '{col}': 'mean' requires numeric column; skipped"
                )
                continue
            if not out[col].notna().any():
                warnings.append(
                    f"Missing values '{col}': column is all-NaN; cannot compute mean; skipped"
                )
                continue
            out[col] = out[col].fillna(out[col].mean())
        elif action == "median":
            if not _is_numeric_non_bool(out[col]):
                warnings.append(
                    f"Missing values '{col}': 'median' requires numeric column; skipped"
                )
                continue
            if not out[col].notna().any():
                warnings.append(
                    f"Missing values '{col}': column is all-NaN; cannot compute median; skipped"
                )
                continue
            out[col] = out[col].fillna(out[col].median())
        elif action == "mode":
            mode_values = out[col].mode(dropna=True)
            if mode_values.empty:
                warnings.append(
                    f"Missing values '{col}': column is all-NaN/empty; cannot compute mode; skipped"
                )
                continue
            out[col] = out[col].fillna(mode_values.iloc[0])
    return out


def remove_duplicates(df: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    """Drop duplicate rows keeping the first occurrence and record the removed count."""
    before = len(df)
    out = df.drop_duplicates(keep="first").copy()
    removed = before - len(out)
    if removed > 0:
        warnings.append(f"Removed {removed} duplicate row(s)")
    return out


def apply_case_normalization(
    df: pd.DataFrame,
    mapping: dict[str, CaseStrategy],
    warnings: list[str],
) -> pd.DataFrame:
    """Normalize string casing (``upper`` / ``lower``) while preserving NaN values.

    Non-string/object columns and unknown columns emit a warning and are skipped.
    """
    out = df.copy()
    for col in dict.fromkeys(mapping):
        norm = mapping[col]
        if norm == "none":
            continue
        if col not in out.columns:
            warnings.append(f"Case normalization: column '{col}' not found; skipped")
            continue
        if not (
            pd.api.types.is_string_dtype(out[col])
            or pd.api.types.is_object_dtype(out[col])
        ):
            warnings.append(
                f"Case normalization '{col}': non-string column; skipped"
            )
            continue

        if norm == "upper":
            out[col] = out[col].apply(lambda v: str(v).upper() if pd.notna(v) else v)
        elif norm == "lower":
            out[col] = out[col].apply(lambda v: str(v).lower() if pd.notna(v) else v)
    return out
