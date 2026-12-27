"""Offline dataset profiling reports via ydata-profiling (Phase 1 skeleton)."""

from __future__ import annotations

from pathlib import Path


def generate_raw_report(dataset_path: Path, output_html: Path) -> Path:
    """Generate a profiling report for the raw uploaded dataset."""
    raise NotImplementedError("Phase 1: generate_raw_report is not implemented yet")


def generate_clean_report(
    train_path: Path,
    test_path: Path,
    output_html: Path,
) -> Path:
    """Generate a profiling report from the merged cleaned train/test splits."""
    raise NotImplementedError("Phase 1: generate_clean_report is not implemented yet")
