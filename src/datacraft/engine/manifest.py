"""Per-run reproducibility manifest (Phase 1 skeleton)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class RunManifest:
    """Metadata recorded alongside every completed pipeline run.

    Captures tool/library versions, input dataset SHA-256, train/test row counts,
    selected feature names, and collected warnings.
    """

    datacraft_version: str
    library_versions: dict[str, str]
    dataset_sha256: str
    task_type: str
    train_rows: int
    test_rows: int
    features: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def build_manifest(
    dataset_path: Path,
    task_type: str,
    train_rows: int,
    test_rows: int,
    features: list[str],
    warnings: list[str],
) -> RunManifest:
    """Construct a ``RunManifest`` populated with versions, hash, and summary stats."""
    raise NotImplementedError("Phase 1: build_manifest is not implemented yet")


def write_manifest(manifest: RunManifest, output_path: Path) -> Path:
    """Persist ``manifest`` as canonical JSON to ``output_path``."""
    raise NotImplementedError("Phase 1: write_manifest is not implemented yet")
