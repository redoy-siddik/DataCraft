"""Per-run reproducibility manifest construction and persistence."""

from __future__ import annotations

import importlib.metadata
import json
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from datacraft import __version__
from datacraft.engine.config import PipelineConfig
from datacraft.engine.io import sha256_file
from datacraft.engine.task import TaskType

_TRACKED_PACKAGES = ("numpy", "pandas", "scipy", "scikit-learn", "ydata-profiling")


def _package_version(dist_name: str) -> str:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


def build_manifest(
    *,
    dataset_path: Path,
    config: PipelineConfig,
    detected_task: TaskType,
    stratify_applied: bool,
    initial_rows: int,
    after_quality_rows: int,
    train_rows: int,
    test_rows: int,
    selected_features: list[str],
    feature_selection: dict[str, Any] | None,
    log_shifts: dict[str, Any],
    winsor_limits: dict[str, tuple[float, float]],
    target_metadata: dict[str, Any],
    warnings: list[str],
    duration_seconds: float,
) -> dict[str, Any]:
    """Construct a JSON-serializable reproducibility manifest for a pipeline run."""
    target = Path(dataset_path)
    library_versions = {pkg: _package_version(pkg) for pkg in _TRACKED_PACKAGES}
    winsor_json = {
        col: {"lower": float(bounds[0]), "upper": float(bounds[1])}
        for col, bounds in winsor_limits.items()
    }

    return {
        "datacraft_version": __version__,
        "python_version": platform.python_version(),
        "library_versions": library_versions,
        "dataset_filename": target.name,
        "dataset_sha256": sha256_file(target),
        "config": json.loads(config.canonical_json()),
        "detected_task": detected_task,
        "stratify_applied": bool(stratify_applied),
        "rows": {
            "initial": int(initial_rows),
            "after_quality": int(after_quality_rows),
            "train": int(train_rows),
            "test": int(test_rows),
        },
        "selected_features": list(selected_features),
        "feature_selection": feature_selection,
        "log_shifts": log_shifts,
        "winsor_limits": winsor_json,
        "target_metadata": target_metadata,
        "warnings": list(warnings),
        "created_at": datetime.now(UTC).isoformat(),
        "duration_seconds": round(float(duration_seconds), 4),
    }


def write_manifest(manifest: dict[str, Any], output_path: Path) -> Path:
    """Persist ``manifest`` as formatted JSON with sorted keys."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return target
