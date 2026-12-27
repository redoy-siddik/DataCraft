"""End-to-end tests for run_pipeline, determinism, manifest, and ML-readiness gate."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from datacraft.engine.config import FeatureSelectionConfig, PipelineConfig
from datacraft.engine.pipeline import run_pipeline


def _has_no_nan_or_inf(csv_path: Path) -> bool:
    df = pd.read_csv(csv_path)
    if df.isna().any().any():
        return False
    for col in df.columns:
        if (
            pd.api.types.is_numeric_dtype(df[col])
            and not pd.api.types.is_bool_dtype(df[col])
            and np.isinf(df[col].to_numpy(dtype=float)).any()
        ):
            return False
    return True


def test_pipeline_end_to_end_classification_and_determinism(
    fixtures_dir: Path,
    tmp_path: Path,
) -> None:
    dataset = fixtures_dir / "messy_classification.csv"
    cfg = PipelineConfig(
        missing_values={"income": "median", "city": "mode"},
        remove_duplicates=True,
        case_normalization={"city": "lower"},
        delete_columns=["id"],
        target_column="label",
        train_percent=80,
        stratify=True,
        random_state=42,
        onehot_columns=["city"],
        minmax_columns=["income"],
        feature_selection=FeatureSelectionConfig(
            enabled=True,
            method="hybrid",
            particles=5,
            iterations=5,
            target_count=2,
        ),
        target_handling="label",
    )

    out_1 = tmp_path / "run_1"
    out_2 = tmp_path / "run_2"
    res_1 = run_pipeline(dataset, cfg, out_1)
    run_pipeline(dataset, cfg, out_2)

    assert res_1.detected_task == "classification"
    assert res_1.stratify_applied is True

    csv_names = ["X_train.csv", "X_test.csv", "y_train.csv", "y_test.csv", "combined.csv"]
    for name in csv_names:
        p1 = out_1 / name
        p2 = out_2 / name
        assert p1.exists()
        assert p2.exists()
        assert _has_no_nan_or_inf(p1)
        assert p1.read_bytes() == p2.read_bytes()

    combined = pd.read_csv(out_1 / "combined.csv")
    split_counts = combined["_split"].value_counts().to_dict()
    assert split_counts["train"] == res_1.train_rows
    assert split_counts["test"] == res_1.test_rows

    with zipfile.ZipFile(out_1 / "separated.zip", "r") as zf:
        assert sorted(zf.namelist()) == sorted(
            ["X_train.csv", "X_test.csv", "y_train.csv", "y_test.csv"]
        )
    # Fixed ZipInfo timestamps make separated.zip byte-identical across runs.
    assert (out_1 / "separated.zip").read_bytes() == (out_2 / "separated.zip").read_bytes()

    manifest = json.loads((out_1 / "manifest.json").read_text(encoding="utf-8"))
    for key in (
        "datacraft_version",
        "python_version",
        "library_versions",
        "dataset_sha256",
        "dataset_filename",
        "config",
        "detected_task",
        "stratify_applied",
        "rows",
        "selected_features",
        "log_shifts",
        "winsor_limits",
        "warnings",
        "created_at",
        "duration_seconds",
    ):
        assert key in manifest
    assert manifest["rows"]["initial"] == 10
    assert manifest["rows"]["after_quality"] == 9
    assert len(manifest["selected_features"]) == 2


def test_pipeline_regression_stratify_warning_and_target_log(
    fixtures_dir: Path,
    tmp_path: Path,
) -> None:
    dataset = fixtures_dir / "regression.csv"
    cfg = PipelineConfig(
        target_column="price",
        stratify=True,
        target_handling="log",
    )
    res = run_pipeline(dataset, cfg, tmp_path / "reg_run")
    assert res.detected_task == "regression"
    assert res.stratify_applied is False
    assert any("ignored for regression" in w for w in res.warnings)
    assert "target_log_shift" in res.manifest["target_metadata"]
    assert _has_no_nan_or_inf(res.x_train_path)
    assert _has_no_nan_or_inf(res.x_test_path)
    assert _has_no_nan_or_inf(res.y_train_path)
    assert _has_no_nan_or_inf(res.y_test_path)


def test_pipeline_readiness_gate_rejects_remaining_nans(
    fixtures_dir: Path,
    tmp_path: Path,
) -> None:
    dataset = fixtures_dir / "nan_heavy.csv"
    cfg = PipelineConfig(
        target_column="target",
        missing_values={"a": "none", "b": "none"},
    )
    with pytest.raises(ValueError, match=r"(?i)choose mean/median/mode imputation") as exc_info:
        run_pipeline(dataset, cfg, tmp_path / "nan_run")

    msg = str(exc_info.value)
    assert "a" in msg
    assert "b" in msg
