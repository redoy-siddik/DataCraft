"""Tests for DATACRAFT_HOME path resolution and directory creation."""

from __future__ import annotations

from pathlib import Path

from datacraft.paths import ensure_dirs, get_data_dir, get_db_path, get_paths


def test_env_override_respected(datacraft_home: Path) -> None:
    resolved = datacraft_home.resolve()
    assert get_data_dir() == resolved
    assert get_db_path() == resolved / "datacraft.db"

    paths = get_paths()
    assert paths.root == resolved
    assert paths.uploads_raw == resolved / "uploads" / "raw"
    assert paths.runs == resolved / "runs"
    assert paths.reports == resolved / "reports"
    assert paths.logs == resolved / "logs"
    assert paths.db_path == resolved / "datacraft.db"


def test_ensure_dirs_is_idempotent(datacraft_home: Path) -> None:
    first = ensure_dirs()
    second = ensure_dirs()
    assert first == second
    for directory in (
        first.root,
        first.uploads_raw,
        first.runs,
        first.reports,
        first.logs,
    ):
        assert directory.is_dir()
    assert first.root == datacraft_home.resolve()
