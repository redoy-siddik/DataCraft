"""Frozen-safe resource path resolution for DataCraft.

Under PyInstaller (``sys.frozen``), resources live inside ``sys._MEIPASS``.
In development, resources resolve relative to the repository root.
"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return ``True`` when running inside a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def get_bundle_root() -> Path:
    """Return the root directory containing bundled read-only assets."""
    if is_frozen():
        return Path(sys._MEIPASS).resolve()  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2]


def get_web_dir() -> Path:
    """Return the path to the static ``web/`` directory."""
    return get_bundle_root() / "web"


def get_branding_dir() -> Path:
    """Return the path to the ``branding/`` directory."""
    return get_bundle_root() / "branding"


def get_demo_data_dir() -> Path:
    """Return the path to the bundled ``demo_data/`` CSV directory."""
    if is_frozen():
        candidate = get_bundle_root() / "datacraft" / "demo_data"
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parent / "demo_data"


def get_schema_sql_path() -> Path:
    """Return the path to ``server/schema.sql``."""
    if is_frozen():
        candidate = get_bundle_root() / "datacraft" / "server" / "schema.sql"
        if candidate.is_file():
            return candidate
    return Path(__file__).resolve().parent / "server" / "schema.sql"
