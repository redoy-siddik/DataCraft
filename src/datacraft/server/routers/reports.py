"""HTML profiling report listing and sandboxed serving routes."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse

from datacraft.server.auth import CurrentUser, DbConn
from datacraft.server.errors import ApiError

router = APIRouter(prefix="/api/reports", tags=["reports"])

# No allow-same-origin: report scripts run isolated and cannot touch cookies/origin.
REPORT_CSP = "sandbox allow-scripts allow-popups"


def _serialize_report(row: sqlite3.Row) -> dict[str, Any]:
    report_id = int(row["id"])
    return {
        "id": report_id,
        "dataset_id": int(row["dataset_id"]),
        "run_id": int(row["run_id"]) if row["run_id"] is not None else None,
        "kind": str(row["kind"]),
        "url": f"/api/reports/{report_id}",
        "created_at": str(row["created_at"]),
    }


@router.get("")
def list_reports(
    user: CurrentUser,
    conn: DbConn,
    dataset_id: int | None = Query(default=None),
    run_id: int | None = Query(default=None),
) -> dict[str, Any]:
    """List owned profiling reports with optional ``dataset_id`` / ``run_id`` filters."""
    clauses = ["user_id = ?"]
    params: list[Any] = [int(user["id"])]
    if dataset_id is not None:
        clauses.append("dataset_id = ?")
        params.append(dataset_id)
    if run_id is not None:
        clauses.append("run_id = ?")
        params.append(run_id)

    where_sql = " AND ".join(clauses)
    rows = conn.execute(
        f"""
        SELECT id, dataset_id, run_id, kind, created_at
        FROM reports
        WHERE {where_sql}
        ORDER BY id DESC;
        """,
        tuple(params),
    ).fetchall()
    return {"items": [_serialize_report(row) for row in rows]}


@router.get("/{report_id}")
def get_report_html(report_id: int, user: CurrentUser, conn: DbConn) -> HTMLResponse:
    """Serve an owned HTML report inside a restrictive CSP sandbox."""
    row = conn.execute(
        """
        SELECT id, path
        FROM reports
        WHERE id = ? AND user_id = ?;
        """,
        (report_id, int(user["id"])),
    ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Report not found")

    report_path = Path(str(row["path"]))
    if not report_path.is_file():
        raise ApiError(404, "not_found", "Report file not found on disk")

    html = report_path.read_text(encoding="utf-8")
    return HTMLResponse(
        content=html,
        headers={
            "Content-Security-Policy": REPORT_CSP,
            "X-Content-Type-Options": "nosniff",
        },
    )
