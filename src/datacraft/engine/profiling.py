"""Offline dataset profiling reports via ydata-profiling."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from datacraft.engine.io import read_dataset

# Must be set before importing ydata_profiling so tqdm never emits TTY escape codes.
os.environ.setdefault("TQDM_DISABLE", "1")


def profile_raw(dataset_path: Path, report_path: Path) -> Path:
    """Generate an HTML profiling report for the raw uploaded dataset."""
    os.environ.setdefault("TQDM_DISABLE", "1")
    from ydata_profiling import ProfileReport

    df = read_dataset(dataset_path)
    target = Path(report_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    report = ProfileReport(
        df,
        title="DataCraft — Raw Dataset Profile",
        explorative=True,
    )
    report.to_file(target)
    return target


def merge_clean_splits(output_dir: Path, target_column: str) -> pd.DataFrame:
    """Read the 4 split CSVs, attach target column, and concatenate without ``_split``."""
    root = Path(output_dir)
    x_train = pd.read_csv(root / "X_train.csv")
    x_test = pd.read_csv(root / "X_test.csv")
    y_train = pd.read_csv(root / "y_train.csv")
    y_test = pd.read_csv(root / "y_test.csv")

    train_df = x_train.copy()
    train_df[target_column] = y_train.iloc[:, 0].to_numpy()
    test_df = x_test.copy()
    test_df[target_column] = y_test.iloc[:, 0].to_numpy()
    return pd.concat([train_df, test_df], ignore_index=True)


def profile_clean_splits(output_dir: Path, target_column: str, report_path: Path) -> Path:
    """Generate an HTML profiling report from the merged cleaned train/test splits."""
    os.environ.setdefault("TQDM_DISABLE", "1")
    from ydata_profiling import ProfileReport

    merged = merge_clean_splits(output_dir, target_column)
    target = Path(report_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    report = ProfileReport(
        merged,
        title="DataCraft — Clean Dataset Profile",
        explorative=True,
    )
    report.to_file(target)
    return target
