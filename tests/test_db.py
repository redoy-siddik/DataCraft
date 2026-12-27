"""Tests for SQLite connection factory, pragmas, schema idempotency, and cascades."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from datacraft.server.db import apply_schema, connect


def test_schema_applies_twice_cleanly_and_sets_pragmas(datacraft_home: Path) -> None:
    conn = connect()
    try:
        apply_schema(conn)
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        foreign_keys = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert str(journal_mode).lower() == "wal"
        assert foreign_keys == 1
        assert conn.row_factory is sqlite3.Row

        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        assert {"users", "datasets", "runs", "reports", "events"}.issubset(tables)

        indexes = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index';"
            ).fetchall()
        }
        assert {
            "idx_datasets_user_id",
            "idx_runs_user_id",
            "idx_runs_status",
            "idx_reports_user_id",
        }.issubset(indexes)
    finally:
        conn.close()

    assert (datacraft_home.resolve() / "datacraft.db").exists()


def test_constraints_and_fk_cascade(datacraft_home: Path) -> None:
    del datacraft_home
    conn = connect()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?);",
                ("ab", "hash"),
            )

        cur = conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?);",
            ("alice", "argon2-hash"),
        )
        user_id = cur.lastrowid

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO datasets (
                    user_id, original_name, stored_name, file_type, size_bytes, sha256
                )
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (user_id, "legacy.xls", "legacy_1.xls", "xls", 12, "abc"),
            )

        ds_cur = conn.execute(
            """
            INSERT INTO datasets (
                user_id, original_name, stored_name, file_type, size_bytes, sha256
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (user_id, "data.csv", "data_1.csv", "csv", 128, "deadbeef"),
        )
        dataset_id = ds_cur.lastrowid

        run_cur = conn.execute(
            """
            INSERT INTO runs (dataset_id, user_id, config_json)
            VALUES (?, ?, ?);
            """,
            (dataset_id, user_id, "{}"),
        )
        run_id = run_cur.lastrowid

        conn.execute(
            """
            INSERT INTO reports (user_id, dataset_id, run_id, kind, path)
            VALUES (?, ?, ?, ?, ?);
            """,
            (user_id, dataset_id, run_id, "raw", "reports/raw.html"),
        )
        conn.commit()

        # Deleting a run sets reports.run_id to NULL rather than deleting the report.
        conn.execute("DELETE FROM runs WHERE id = ?;", (run_id,))
        report_row = conn.execute("SELECT run_id FROM reports;").fetchone()
        assert report_row is not None
        assert report_row["run_id"] is None

        # Deleting the user cascades to datasets and reports.
        conn.execute("DELETE FROM users WHERE id = ?;", (user_id,))
        assert conn.execute("SELECT COUNT(*) FROM datasets;").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM reports;").fetchone()[0] == 0
    finally:
        conn.close()
