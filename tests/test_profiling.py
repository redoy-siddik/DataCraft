"""Tests for raw and clean-split ydata-profiling HTML report generation."""

from __future__ import annotations

from pathlib import Path

from datacraft.engine.config import PipelineConfig
from datacraft.engine.pipeline import run_pipeline
from datacraft.engine.profiling import merge_clean_splits, profile_clean_splits, profile_raw


def test_profile_raw_and_clean_splits(fixtures_dir: Path, tmp_path: Path) -> None:
    dataset = fixtures_dir / "regression.csv"
    raw_report = tmp_path / "raw_report.html"
    profile_raw(dataset, raw_report)
    assert raw_report.exists()
    raw_html = raw_report.read_text(encoding="utf-8")
    assert "DataCraft — Raw Dataset Profile" in raw_html

    run_dir = tmp_path / "clean_run"
    cfg = PipelineConfig(target_column="price", stratify=False)
    run_pipeline(dataset, cfg, run_dir)

    merged = merge_clean_splits(run_dir, "price")
    assert "price" in merged.columns
    assert "_split" not in merged.columns

    clean_report = tmp_path / "clean_report.html"
    profile_clean_splits(run_dir, "price", clean_report)
    assert clean_report.exists()
    clean_html = clean_report.read_text(encoding="utf-8")
    assert "DataCraft — Clean Dataset Profile" in clean_html
