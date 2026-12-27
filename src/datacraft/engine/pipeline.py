"""End-to-end leakage-safe preprocessing pipeline orchestrator (Phase 1 skeleton)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from datacraft.engine.config import PipelineConfig
from datacraft.engine.manifest import RunManifest


@dataclass(frozen=True)
class RunResult:
    """Artifacts and manifest produced by a pipeline execution."""

    output_dir: Path
    train_path: Path
    test_path: Path
    manifest_path: Path
    manifest: RunManifest


def run_pipeline(
    dataset_path: Path,
    config: PipelineConfig,
    output_dir: Path,
) -> RunResult:
    """Execute the configured 9-step preprocessing pipeline and write splits + manifest."""
    raise NotImplementedError("Phase 1: run_pipeline is not implemented yet")
