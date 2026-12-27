"""Tests for the canonical PipelineConfig contract."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from datacraft.engine.config import FeatureSelectionConfig, PipelineConfig


def test_defaults_round_trip() -> None:
    cfg = PipelineConfig(target_column="label")
    assert cfg.remove_duplicates is True
    assert cfg.train_percent == 80
    assert cfg.stratify is True
    assert cfg.random_state == 42
    assert cfg.target_handling == "none"
    assert cfg.feature_selection == FeatureSelectionConfig()
    assert cfg.warnings == ()

    raw = cfg.canonical_json()
    parsed = PipelineConfig.model_validate_json(raw)
    assert parsed == cfg
    assert parsed.canonical_json() == raw
    assert "_warnings" not in json.loads(raw)
    assert "warnings" not in json.loads(raw)


def test_canonical_json_is_key_order_independent() -> None:
    cfg_a = PipelineConfig(
        target_column="y",
        missing_values={"b": "mean", "a": "median"},
        case_normalization={"z": "lower", "c": "upper"},
    )
    cfg_b = PipelineConfig(
        target_column="y",
        missing_values={"a": "median", "b": "mean"},
        case_normalization={"c": "upper", "z": "lower"},
    )
    assert cfg_a.canonical_json() == cfg_b.canonical_json()

    keys = list(json.loads(cfg_a.canonical_json()).keys())
    assert keys == sorted(keys)


def test_extra_fields_rejected() -> None:
    with pytest.raises(ValidationError):
        PipelineConfig(target_column="label", targetColumn="label")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        PipelineConfig(
            target_column="label",
            feature_selection={"enabled": True, "bogus": 1},  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("bad_target", ["", "   "])
def test_target_column_must_be_non_empty(bad_target: str) -> None:
    with pytest.raises(ValidationError):
        PipelineConfig(target_column=bad_target)


def test_target_cannot_be_deleted() -> None:
    with pytest.raises(ValidationError, match="target_column"):
        PipelineConfig(target_column="label", delete_columns=["id", "label"])


def test_encoding_overlap_rejected() -> None:
    with pytest.raises(ValidationError, match="onehot_columns"):
        PipelineConfig(
            target_column="label",
            onehot_columns=["city", "dept"],
            label_encode_columns=["dept", "role"],
        )


def test_scaling_overlap_rejected() -> None:
    with pytest.raises(ValidationError, match="scaling group"):
        PipelineConfig(
            target_column="label",
            minmax_columns=["a"],
            standard_columns=["a", "b"],
        )

    with pytest.raises(ValidationError, match="scaling group"):
        PipelineConfig(
            target_column="label",
            standard_columns=["x"],
            log_transform_columns=["x"],
        )

    with pytest.raises(ValidationError, match="scaling group"):
        PipelineConfig(
            target_column="label",
            minmax_columns=["m"],
            log_transform_columns=["m"],
        )


def test_outlier_overlap_is_allowed() -> None:
    cfg = PipelineConfig(
        target_column="label",
        outlier_iqr=["income"],
        outlier_zscore=["income"],
        outlier_winsor=["income"],
    )
    assert cfg.outlier_iqr == ["income"]
    assert cfg.outlier_zscore == ["income"]
    assert cfg.outlier_winsor == ["income"]


def test_stale_deleted_column_references_are_pruned_with_warnings() -> None:
    cfg = PipelineConfig(
        target_column="label",
        delete_columns=["old_num", "old_cat"],
        missing_values={"old_num": "mean", "keep_num": "median"},
        case_normalization={"old_cat": "lower", "keep_cat": "upper"},
        outlier_iqr=["old_num", "keep_num"],
        outlier_zscore=["old_num"],
        outlier_winsor=["old_num"],
        onehot_columns=["old_cat", "keep_cat"],
        label_encode_columns=["keep_other"],
        minmax_columns=["old_num", "keep_num"],
        standard_columns=["keep_std"],
        log_transform_columns=["keep_log"],
    )
    assert cfg.missing_values == {"keep_num": "median"}
    assert cfg.case_normalization == {"keep_cat": "upper"}
    assert cfg.outlier_iqr == ["keep_num"]
    assert cfg.outlier_zscore == []
    assert cfg.outlier_winsor == []
    assert cfg.onehot_columns == ["keep_cat"]
    assert cfg.minmax_columns == ["keep_num"]
    assert len(cfg.warnings) == 7
    assert any("missing_values" in w and "old_num" in w for w in cfg.warnings)
    assert any("onehot_columns" in w and "old_cat" in w for w in cfg.warnings)


def test_bounds_validation() -> None:
    assert PipelineConfig(target_column="y", train_percent=50).train_percent == 50
    assert PipelineConfig(target_column="y", train_percent=95).train_percent == 95

    with pytest.raises(ValidationError):
        PipelineConfig(target_column="y", train_percent=49)
    with pytest.raises(ValidationError):
        PipelineConfig(target_column="y", train_percent=96)

    with pytest.raises(ValidationError):
        FeatureSelectionConfig(particles=4)
    with pytest.raises(ValidationError):
        FeatureSelectionConfig(particles=51)
    with pytest.raises(ValidationError):
        FeatureSelectionConfig(iterations=4)
    with pytest.raises(ValidationError):
        FeatureSelectionConfig(iterations=101)
    with pytest.raises(ValidationError):
        FeatureSelectionConfig(target_count=0)
    with pytest.raises(ValidationError):
        FeatureSelectionConfig(rfe_step=0)
    # target_count upper bound is checked engine-side post-encoding, not in schema.
    assert FeatureSelectionConfig(target_count=500).target_count == 500
