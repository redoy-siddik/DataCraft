"""SQLite connection factory for DataCraft.

Configures WAL journal mode, foreign-key enforcement, and ``sqlite3.Row`` row
factories, and applies ``schema.sql`` idempotently on first connect.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from datacraft.paths import ensure_dirs

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def apply_schema(conn: sqlite3.Connection) -> None:
    """Apply ``schema.sql`` idempotently to an open SQLite connection."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection and ensure the schema is present."""
    if db_path is None:
        resolved = ensure_dirs().db_path
    else:
        resolved = Path(db_path).expanduser().resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    apply_schema(conn)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn
