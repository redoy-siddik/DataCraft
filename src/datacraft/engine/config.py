"""Canonical preprocessing pipeline configuration contract.

This module is the single source of truth for ``PipelineConfig``. It is owned by
the engine package and imported by the server (never the reverse). Instances are
serialized identically to SQLite, disk manifests, and engine invocations using
``snake_case`` field names and ``canonical_json()``.
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator

MissingStrategy = Literal["none", "delete", "flag", "mean", "median", "mode"]
CaseStrategy = Literal["none", "upper", "lower"]
SelectionMethod = Literal["hybrid", "standard", "rfe"]
RfeEstimator = Literal["rf", "linear"]
TargetHandling = Literal["none", "log", "label"]

OUTLIER_ORDER: tuple[str, ...] = ("outlier_iqr", "outlier_zscore", "outlier_winsor")


class FeatureSelectionConfig(BaseModel):
    """Configuration for optional post-encoding feature selection.

    Note: ``target_count`` only enforces ``ge=1`` at schema-validation time. Its
    upper bound (number of available encoded features) is checked engine-side
    post-encoding via auto-clamp and a manifest warning, eliminating the legacy
    UI/backend mismatch.
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    method: SelectionMethod = "hybrid"
    particles: int = Field(default=20, ge=5, le=50)
    iterations: int = Field(default=30, ge=5, le=100)
    target_count: int = Field(default=10, ge=1)
    rfe_step: int = Field(default=1, ge=1)
    rfe_estimator: RfeEstimator = "rf"


class PipelineConfig(BaseModel):
    """Canonical 9-step preprocessing configuration contract.

    Outlier handling:
        Overlap across ``outlier_iqr``, ``outlier_zscore``, and ``outlier_winsor``
        is allowed. When a column appears in multiple lists, the engine applies
        them in deterministic order: **IQR -> Z-score -> Winsorize**.

    Deleted-column pruning:
        Stale column references in preprocessing maps/lists that also appear in
        ``delete_columns`` are pruned during validation rather than rejected; the
        resulting notices are exposed via the ``warnings`` property (excluded from
        ``model_dump()`` and ``canonical_json()``).
    """

    model_config = ConfigDict(extra="forbid")

    missing_values: dict[str, MissingStrategy] = Field(default_factory=dict)
    remove_duplicates: bool = True
    case_normalization: dict[str, CaseStrategy] = Field(default_factory=dict)
    delete_columns: list[str] = Field(default_factory=list)
    target_column: str = Field(..., min_length=1)
    train_percent: int = Field(default=80, ge=50, le=95)
    stratify: bool = True
    random_state: int = 42

    outlier_iqr: list[str] = Field(default_factory=list)
    outlier_zscore: list[str] = Field(default_factory=list)
    outlier_winsor: list[str] = Field(default_factory=list)

    onehot_columns: list[str] = Field(default_factory=list)
    label_encode_columns: list[str] = Field(default_factory=list)

    minmax_columns: list[str] = Field(default_factory=list)
    standard_columns: list[str] = Field(default_factory=list)
    log_transform_columns: list[str] = Field(default_factory=list)

    feature_selection: FeatureSelectionConfig = Field(default_factory=FeatureSelectionConfig)
    target_handling: TargetHandling = "none"

    _warnings: list[str] = PrivateAttr(default_factory=list)

    @property
    def warnings(self) -> tuple[str, ...]:
        """Validation notices collected while pruning stale deleted-column references."""
        return tuple(self._warnings)

    @field_validator("target_column")
    @classmethod
    def _validate_target_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("target_column must be non-empty")
        return value

    @model_validator(mode="after")
    def _validate_and_prune(self) -> PipelineConfig:
        deleted = set(self.delete_columns)

        if self.target_column in deleted:
            raise ValueError(
                f"target_column '{self.target_column}' cannot appear in delete_columns"
            )

        encoding_overlap = sorted(set(self.onehot_columns) & set(self.label_encode_columns))
        if encoding_overlap:
            cols = ", ".join(encoding_overlap)
            raise ValueError(
                f"Columns cannot appear in both onehot_columns and label_encode_columns: {cols}"
            )

        scaling_groups = {
            "minmax_columns": set(self.minmax_columns),
            "standard_columns": set(self.standard_columns),
            "log_transform_columns": set(self.log_transform_columns),
        }
        seen_scaling: dict[str, str] = {}
        scaling_conflicts: dict[str, list[str]] = {}
        for group_name, cols in scaling_groups.items():
            for col in sorted(cols):
                if col in seen_scaling:
                    scaling_conflicts.setdefault(col, [seen_scaling[col]]).append(group_name)
                else:
                    seen_scaling[col] = group_name
        if scaling_conflicts:
            details = "; ".join(
                f"{col} ({', '.join(groups)})"
                for col, groups in sorted(scaling_conflicts.items())
            )
            raise ValueError(
                f"Columns cannot appear in more than one scaling group: {details}"
            )

        warnings: list[str] = []
        if deleted:
            for dict_field in ("missing_values", "case_normalization"):
                mapping: dict[str, str] = getattr(self, dict_field)
                stale_keys = [col for col in mapping if col in deleted]
                if stale_keys:
                    for col in stale_keys:
                        del mapping[col]
                        warnings.append(
                            f"Pruned deleted column '{col}' from {dict_field}"
                        )

            for list_field in (
                "outlier_iqr",
                "outlier_zscore",
                "outlier_winsor",
                "onehot_columns",
                "label_encode_columns",
                "minmax_columns",
                "standard_columns",
                "log_transform_columns",
            ):
                items: list[str] = getattr(self, list_field)
                pruned = [col for col in items if col in deleted]
                if pruned:
                    setattr(self, list_field, [col for col in items if col not in deleted])
                    for col in dict.fromkeys(pruned):
                        warnings.append(
                            f"Pruned deleted column '{col}' from {list_field}"
                        )

        self._warnings = warnings
        return self

    def canonical_json(self) -> str:
        """Return a deterministic JSON representation with sorted keys."""
        return json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
