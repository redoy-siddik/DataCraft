"""SQLite connection factory, idempotent migrations, audit events, and recovery."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

from fastapi import Request

from datacraft.paths import ensure_dirs
from datacraft.resources import get_schema_sql_path

SCHEMA_PATH = get_schema_sql_path()
INTERRUPTED_MESSAGE = "Interrupted by app restart"


def _ensure_column(
    conn: sqlite3.Connection,
    table: str,
    column: str,
    definition: str,
) -> None:
    """Add ``column`` to ``table`` if absent (idempotent additive migration)."""
    existing = {
        row["name"] if isinstance(row, sqlite3.Row) else row[1]
        for row in conn.execute(f"PRAGMA table_info({table});").fetchall()
    }
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def apply_migrations(conn: sqlite3.Connection) -> None:
    """Run additive idempotent migrations so older databases upgrade cleanly."""
    _ensure_column(conn, "users", "session_id", "TEXT")
    conn.commit()


def apply_schema(conn: sqlite3.Connection) -> None:
    """Apply ``schema.sql`` and additive migrations idempotently."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    apply_migrations(conn)


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection (WAL, FK=ON, Row factory, timeout=30)."""
    if db_path is None:
        resolved = ensure_dirs().db_path
    else:
        resolved = Path(db_path).expanduser().resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(resolved, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    apply_schema(conn)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """FastAPI dependency yielding a per-request SQLite connection."""
    db_path: Path = request.app.state.paths.db_path
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def log_event(
    conn: sqlite3.Connection,
    *,
    user_id: int | None,
    entity: str,
    entity_id: int | None,
    action: str,
    message: str,
) -> None:
    """Insert an application-level audit row into ``events``."""
    conn.execute(
        """
        INSERT INTO events (user_id, entity, entity_id, action, message)
        VALUES (?, ?, ?, ?, ?);
        """,
        (user_id, entity, entity_id, action, message),
    )


def recover_interrupted_work(conn: sqlite3.Connection) -> tuple[int, int]:
    """Mark queued/running jobs and runs as failed after an unclean restart."""
    stuck_jobs = conn.execute(
        "SELECT id, user_id FROM jobs WHERE status IN ('queued', 'running');"
    ).fetchall()
    stuck_runs = conn.execute(
        "SELECT id, user_id FROM runs WHERE status IN ('queued', 'running');"
    ).fetchall()

    if stuck_jobs:
        conn.execute(
            """
            UPDATE jobs
            SET status = 'failed',
                error_message = ?,
                finished_at = datetime('now')
            WHERE status IN ('queued', 'running');
            """,
            (INTERRUPTED_MESSAGE,),
        )
        for row in stuck_jobs:
            log_event(
                conn,
                user_id=row["user_id"],
                entity="job",
                entity_id=row["id"],
                action="recovered_failed",
                message=INTERRUPTED_MESSAGE,
            )

    if stuck_runs:
        conn.execute(
            """
            UPDATE runs
            SET status = 'failed',
                error_message = ?,
                finished_at = datetime('now')
            WHERE status IN ('queued', 'running');
            """,
            (INTERRUPTED_MESSAGE,),
        )
        for row in stuck_runs:
            log_event(
                conn,
                user_id=row["user_id"],
                entity="run",
                entity_id=row["id"],
                action="recovered_failed",
                message=INTERRUPTED_MESSAGE,
            )

    conn.commit()
    return len(stuck_jobs), len(stuck_runs)
