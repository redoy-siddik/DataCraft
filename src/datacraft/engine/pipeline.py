"""End-to-end leakage-safe preprocessing pipeline orchestrator."""

from __future__ import annotations

import math
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from datacraft.engine.config import PipelineConfig
from datacraft.engine.encoding import encode_label, encode_onehot
from datacraft.engine.io import read_dataset
from datacraft.engine.manifest import build_manifest, write_manifest
from datacraft.engine.outliers import apply_iqr, apply_winsor, apply_zscore, fit_winsor_limits
from datacraft.engine.quality import (
    apply_case_normalization,
    apply_missing_values,
    remove_duplicates,
)
from datacraft.engine.scaling import log_transform, scale_minmax, scale_standard
from datacraft.engine.selection import apply_feature_selection
from datacraft.engine.target import handle_target
from datacraft.engine.task import TaskType, detect_task

_FIXED_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


@dataclass(frozen=True)
class RunResult:
    """Artifacts, summary counts, warnings, and manifest produced by a pipeline run."""

    output_dir: Path
    x_train_path: Path
    x_test_path: Path
    y_train_path: Path
    y_test_path: Path
    combined_path: Path
    zip_path: Path
    manifest_path: Path
    train_rows: int
    test_rows: int
    detected_task: TaskType
    stratify_applied: bool
    feature_selection: dict[str, Any] | None
    manifest: dict[str, Any]
    warnings: list[str]


def _find_invalid_values(df: pd.DataFrame, split_label: str) -> list[str]:
    issues: list[str] = []
    for col in df.columns:
        series = df[col]
        has_nan = bool(series.isna().any())
        has_inf = False
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            arr = series.to_numpy(dtype=float, na_value=0.0)
            has_inf = bool(np.isinf(arr).any())
        if has_nan or has_inf:
            problems = []
            if has_nan:
                problems.append("NaN")
            if has_inf:
                problems.append("inf")
            issues.append(f"{split_label}.{col} ({'/'.join(problems)})")
    return issues


def _assert_ml_ready(
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    y_train: pd.Series,
    y_test: pd.Series,
) -> None:
    issues: list[str] = []
    issues.extend(_find_invalid_values(x_train, "X_train"))
    issues.extend(_find_invalid_values(x_test, "X_test"))
    issues.extend(_find_invalid_values(y_train.to_frame(), "y_train"))
    issues.extend(_find_invalid_values(y_test.to_frame(), "y_test"))

    if issues:
        cols_summary = ", ".join(issues)
        raise ValueError(
            f"Pipeline output is not ML-ready; remaining invalid values in: {cols_summary}. "
            "Choose mean/median/mode imputation for these columns (or delete rows with NaN)."
        )


def _write_deterministic_zip(zip_path: Path, files: list[Path]) -> None:
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            info = zipfile.ZipInfo(
                filename=file_path.name,
                date_time=_FIXED_ZIP_TIMESTAMP,
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, file_path.read_bytes())


def run_pipeline(
    dataset_path: Path,
    config: PipelineConfig,
    output_dir: Path,
) -> RunResult:
    """Execute the full leakage-safe 9-step preprocessing pipeline.

    Stage order:
        1. Quality (full dataset): missing values -> deduplication -> case normalization
        2. Drop configured ``delete_columns`` (absent columns emit warnings)
        3. Separate ``target_column`` (missing target raises ``ValueError``)
        4. Task detection on full ``y`` (label-cardinality only) + train/test split
        5. Outliers (train-only for row drops; winsor limits fit train, clip both)
        6. Encoding (fit train, transform test): one-hot -> label
        7. Scaling (fit train, transform both): minmax -> standard -> log
        8. Feature selection (train-only, post-encoding)
        9. Target handling (fit train, transform both)
        10. Final ML-readiness gate (zero NaN/inf across all 4 splits)
    """
    start_time = time.perf_counter()
    warnings: list[str] = list(config.warnings)

    df = read_dataset(dataset_path)
    initial_rows = len(df)

    # Stage 1: data quality (full dataset).
    df = apply_missing_values(df, config.missing_values, warnings)
    if config.remove_duplicates:
        df = remove_duplicates(df, warnings)
    df = apply_case_normalization(df, config.case_normalization, warnings)
    after_quality_rows = len(df)

    # Stage 2: drop configured columns.
    delete_unique = list(dict.fromkeys(config.delete_columns))
    present_delete = [col for col in delete_unique if col in df.columns]
    absent_delete = [col for col in delete_unique if col not in df.columns]
    for col in absent_delete:
        warnings.append(f"Delete columns: column '{col}' not found; skipped")
    if present_delete:
        df = df.drop(columns=present_delete)

    # Stage 3: target separation.
    target = config.target_column
    if target not in df.columns:
        raise ValueError(
            f"Target column '{target}' not found in dataset after column deletion"
        )
    y = df[target].copy()
    x = df.drop(columns=[target])

    # Stage 4: task detection (label-cardinality only on full y) + train/test split.
    task = detect_task(y)
    train_size = float(config.train_percent) / 100.0
    n_rows = len(y)
    n_train_est = int(math.floor(n_rows * train_size))
    n_test_est = n_rows - n_train_est

    stratify_arg: pd.Series | None = None
    stratify_applied = False
    if config.stratify:
        if task == "regression":
            warnings.append("Stratify ignored for regression tasks")
        elif y.isna().any():
            warnings.append("Stratify skipped because target column contains NaN values")
        else:
            counts = y.value_counts(dropna=True)
            n_classes = int(counts.shape[0])
            min_count = int(counts.min()) if not counts.empty else 0
            if n_classes < 2:
                warnings.append("Stratify skipped because target has fewer than 2 classes")
            elif min_count < 2:
                warnings.append(
                    "Stratify skipped because at least one class has fewer than 2 samples"
                )
            elif min(n_train_est, n_test_est) < n_classes:
                warnings.append(
                    f"Stratify skipped because split size ({min(n_train_est, n_test_est)}) "
                    f"is smaller than class count ({n_classes})"
                )
            else:
                stratify_arg = y
                stratify_applied = True

    x_train, x_test, y_train, y_test = train_test_split(
        x,
        y,
        train_size=train_size,
        random_state=config.random_state,
        stratify=stratify_arg,
    )

    # Stage 5: outliers (IQR -> Z-score -> Winsorize; winsor clips both splits with train bounds).
    if config.outlier_iqr:
        x_train, y_train = apply_iqr(x_train, y_train, config.outlier_iqr, warnings)
    if config.outlier_zscore:
        x_train, y_train = apply_zscore(x_train, y_train, config.outlier_zscore, warnings)
    winsor_limits: dict[str, tuple[float, float]] = {}
    if config.outlier_winsor:
        winsor_limits = fit_winsor_limits(x_train, config.outlier_winsor, warnings)
        x_train = apply_winsor(x_train, winsor_limits)
        x_test = apply_winsor(x_test, winsor_limits)

    # Stage 6: encoding (fit train, transform test).
    if config.onehot_columns:
        x_train, x_test = encode_onehot(x_train, x_test, config.onehot_columns, warnings)
    if config.label_encode_columns:
        x_train, x_test = encode_label(x_train, x_test, config.label_encode_columns, warnings)

    # Stage 7: scaling (fit train, transform both).
    if config.minmax_columns:
        x_train, x_test = scale_minmax(x_train, x_test, config.minmax_columns, warnings)
    if config.standard_columns:
        x_train, x_test = scale_standard(x_train, x_test, config.standard_columns, warnings)
    log_shifts: dict[str, Any] = {}
    if config.log_transform_columns:
        x_train, x_test, log_shifts = log_transform(
            x_train, x_test, config.log_transform_columns, warnings
        )

    # Stage 8: feature selection (train-only, post-encoding).
    x_train, x_test, fs_meta = apply_feature_selection(
        x_train,
        y_train,
        x_test,
        config.feature_selection,
        task,
        warnings,
        random_state=config.random_state,
    )

    # Stage 9: target handling (fit train, transform both).
    y_train, y_test, target_metadata = handle_target(
        y_train,
        y_test,
        config.target_handling,
        task,
        warnings,
    )
    y_train = y_train.copy()
    y_test = y_test.copy()
    y_train.name = target
    y_test.name = target

    # Final ML-readiness gate: no NaN/inf allowed in any output split.
    _assert_ml_ready(x_train, x_test, y_train, y_test)

    # Write deterministic artifacts.
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    x_train_path = out_dir / "X_train.csv"
    x_test_path = out_dir / "X_test.csv"
    y_train_path = out_dir / "y_train.csv"
    y_test_path = out_dir / "y_test.csv"
    combined_path = out_dir / "combined.csv"
    zip_path = out_dir / "separated.zip"
    manifest_path = out_dir / "manifest.json"

    x_train.to_csv(x_train_path, index=False)
    x_test.to_csv(x_test_path, index=False)
    y_train.to_frame().to_csv(y_train_path, index=False)
    y_test.to_frame().to_csv(y_test_path, index=False)

    train_combined = x_train.copy()
    train_combined[target] = y_train.to_numpy()
    train_combined["_split"] = "train"
    test_combined = x_test.copy()
    test_combined[target] = y_test.to_numpy()
    test_combined["_split"] = "test"
    pd.concat([train_combined, test_combined], ignore_index=True).to_csv(
        combined_path, index=False
    )

    _write_deterministic_zip(
        zip_path,
        [x_train_path, x_test_path, y_train_path, y_test_path],
    )

    duration = time.perf_counter() - start_time
    manifest = build_manifest(
        dataset_path=dataset_path,
        config=config,
        detected_task=task,
        stratify_applied=stratify_applied,
        initial_rows=initial_rows,
        after_quality_rows=after_quality_rows,
        train_rows=len(x_train),
        test_rows=len(x_test),
        selected_features=list(x_train.columns),
        feature_selection=fs_meta,
        log_shifts=log_shifts,
        winsor_limits=winsor_limits,
        target_metadata=target_metadata,
        warnings=warnings,
        duration_seconds=duration,
    )
    write_manifest(manifest, manifest_path)

    return RunResult(
        output_dir=out_dir,
        x_train_path=x_train_path,
        x_test_path=x_test_path,
        y_train_path=y_train_path,
        y_test_path=y_test_path,
        combined_path=combined_path,
        zip_path=zip_path,
        manifest_path=manifest_path,
        train_rows=len(x_train),
        test_rows=len(x_test),
        detected_task=task,
        stratify_applied=stratify_applied,
        feature_selection=fs_meta,
        manifest=manifest,
        warnings=warnings,
    )
