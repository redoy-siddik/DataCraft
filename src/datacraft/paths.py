"""Filesystem path resolution for DataCraft runtime data.

Uses ``platformdirs.user_data_dir("DataCraft")`` by default and honours the
``DATACRAFT_HOME`` environment variable for development and tests.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "DataCraft"
ENV_HOME = "DATACRAFT_HOME"


@dataclass(frozen=True)
class DataCraftPaths:
    """Resolved directory and database paths under the DataCraft data root."""

    root: Path
    uploads_raw: Path
    runs: Path
    reports: Path
    logs: Path
    db_path: Path


def get_data_dir() -> Path:
    """Return the active DataCraft data root directory.

    If ``DATACRAFT_HOME`` is set and non-empty, its resolved path is used;
    otherwise falls back to ``platformdirs.user_data_dir("DataCraft")``.
    """
    override = os.environ.get(ENV_HOME, "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path(user_data_dir(APP_NAME, appauthor=False))


def get_paths(root: Path | None = None) -> DataCraftPaths:
    """Build all DataCraft runtime paths relative to ``root`` (or active data dir)."""
    base = (root if root is not None else get_data_dir()).expanduser().resolve()
    return DataCraftPaths(
        root=base,
        uploads_raw=base / "uploads" / "raw",
        runs=base / "runs",
        reports=base / "reports",
        logs=base / "logs",
        db_path=base / "datacraft.db",
    )


def ensure_dirs(paths: DataCraftPaths | None = None) -> DataCraftPaths:
    """Create all DataCraft runtime directories idempotently and return the paths."""
    resolved = paths if paths is not None else get_paths()
    for directory in (
        resolved.root,
        resolved.uploads_raw,
        resolved.runs,
        resolved.reports,
        resolved.logs,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    return resolved


def get_db_path() -> Path:
    """Return the SQLite database path under the active data root."""
    return get_paths().db_path
