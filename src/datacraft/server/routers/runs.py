"""Pipeline run creation, history, detail, deletion, downloads, and clean profiling."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError

from datacraft.engine.config import PipelineConfig
from datacraft.server.auth import CurrentUser, DbConn
from datacraft.server.db import log_event
from datacraft.server.errors import ApiError, format_validation_errors
from datacraft.server.routers.datasets import _get_owned_dataset
from datacraft.server.summary import summarize_config

router = APIRouter(prefix="/api/runs", tags=["runs"])

_ARTIFACTS: dict[str, tuple[str, str]] = {
    "combined": ("combined.csv", "text/csv"),
    "separated": ("separated.zip", "application/zip"),
    "X_train": ("X_train.csv", "text/csv"),
    "X_test": ("X_test.csv", "text/csv"),
    "y_train": ("y_train.csv", "text/csv"),
    "y_test": ("y_test.csv", "text/csv"),
}


class CreateRunRequest(BaseModel):
    """Request body for queueing a new pipeline run."""

    dataset_id: int
    config: dict[str, Any]


def _get_owned_run(conn: sqlite3.Connection, run_id: int, user_id: int) -> sqlite3.Row:
    row = conn.execute(
        """
        SELECT id, dataset_id, user_id, config_json, status, error_message,
               train_rows, test_rows, output_dir, manifest_json,
               created_at, started_at, finished_at
        FROM runs
        WHERE id = ? AND user_id = ?;
        """,
        (run_id, user_id),
    ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Run not found")
    return row


def _serialize_run_summary(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "dataset_id": int(row["dataset_id"]),
        "status": str(row["status"]),
        "summary": summarize_config(str(row["config_json"])),
        "train_rows": row["train_rows"],
        "test_rows": row["test_rows"],
        "error_message": row["error_message"],
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


@router.post("", status_code=202)
def create_run(
    body: CreateRunRequest,
    request: Request,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, int]:
    """Validate ``PipelineConfig`` and enqueue a background pipeline run."""
    user_id = int(user["id"])
    ds_row = _get_owned_dataset(conn, body.dataset_id, user_id)

    try:
        cfg = PipelineConfig.model_validate(body.config)
    except ValidationError as exc:
        raise ApiError(
            422,
            "invalid_config",
            "Pipeline configuration validation failed",
            format_validation_errors(exc.errors()),
        ) from exc

    canonical_json = cfg.canonical_json()
    cur = conn.execute(
        """
        INSERT INTO runs (dataset_id, user_id, config_json, status)
        VALUES (?, ?, ?, 'queued');
        """,
        (body.dataset_id, user_id, canonical_json),
    )
    run_id = int(cur.lastrowid)

    raw_path: Path = request.app.state.paths.uploads_raw / str(ds_row["stored_name"])
    payload = {
        "dataset_path": str(raw_path),
        "config_json": canonical_json,
    }
    job_cur = conn.execute(
        """
        INSERT INTO jobs (user_id, kind, status, payload_json, run_id)
        VALUES (?, 'pipeline', 'queued', ?, ?);
        """,
        (user_id, json.dumps(payload), run_id),
    )
    job_id = int(job_cur.lastrowid)

    log_event(
        conn,
        user_id=user_id,
        entity="run",
        entity_id=run_id,
        action="queued",
        message=f"Queued run on dataset {body.dataset_id}",
    )
    log_event(
        conn,
        user_id=user_id,
        entity="job",
        entity_id=job_id,
        action="queued",
        message=f"Queued pipeline job for run {run_id}",
    )
    conn.commit()

    request.app.state.worker.submit(job_id)
    return {"run_id": run_id, "job_id": job_id}


@router.get("")
def list_runs(
    user: CurrentUser,
    conn: DbConn,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """List owned runs with pagination and human-readable summaries."""
    user_id = int(user["id"])
    offset = (page - 1) * limit
    total = int(
        conn.execute("SELECT COUNT(*) FROM runs WHERE user_id = ?;", (user_id,)).fetchone()[0]
    )
    rows = conn.execute(
        """
        SELECT id, dataset_id, config_json, status, error_message,
               train_rows, test_rows, created_at, started_at, finished_at
        FROM runs
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT ? OFFSET ?;
        """,
        (user_id, limit, offset),
    ).fetchall()

    return {
        "items": [_serialize_run_summary(row) for row in rows],
        "page": page,
        "limit": limit,
        "total": total,
    }


@router.get("/{run_id}")
def get_run(run_id: int, user: CurrentUser, conn: DbConn) -> dict[str, Any]:
    """Return full details for an owned run including manifest and warnings."""
    row = _get_owned_run(conn, run_id, int(user["id"]))
    config_data = json.loads(str(row["config_json"]))
    manifest = json.loads(str(row["manifest_json"])) if row["manifest_json"] else None
    warnings = manifest.get("warnings", []) if isinstance(manifest, dict) else []
    feature_selection = (
        manifest.get("feature_selection") if isinstance(manifest, dict) else None
    )

    return {
        "id": int(row["id"]),
        "dataset_id": int(row["dataset_id"]),
        "status": str(row["status"]),
        "summary": summarize_config(str(row["config_json"])),
        "config": config_data,
        "manifest": manifest,
        "warnings": warnings,
        "feature_selection": feature_selection,
        "train_rows": row["train_rows"],
        "test_rows": row["test_rows"],
        "error_message": row["error_message"],
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


@router.delete("/{run_id}")
def delete_run(
    run_id: int,
    request: Request,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, str]:
    """Delete an owned completed/failed run and safely remove its output directory."""
    user_id = int(user["id"])
    row = _get_owned_run(conn, run_id, user_id)
    if str(row["status"]) in ("queued", "running"):
        raise ApiError(
            409,
            "run_in_progress",
            "Cannot delete a run while it is queued or running",
        )
    output_dir = Path(str(row["output_dir"])) if row["output_dir"] else None
    runs_root: Path = request.app.state.paths.runs.resolve()

    conn.execute("DELETE FROM runs WHERE id = ? AND user_id = ?;", (run_id, user_id))
    log_event(
        conn,
        user_id=user_id,
        entity="run",
        entity_id=run_id,
        action="deleted",
        message=f"Deleted run {run_id}",
    )
    conn.commit()

    if output_dir is not None:
        resolved_out = output_dir.resolve()
        if resolved_out != runs_root and resolved_out.is_relative_to(runs_root):
            shutil.rmtree(resolved_out, ignore_errors=True)
    return {"status": "deleted"}


@router.get("/{run_id}/download")
def download_artifact(
    run_id: int,
    user: CurrentUser,
    conn: DbConn,
    artifact: str = Query(...),
) -> FileResponse:
    """Download a completed run artifact from a fixed filename allowlist."""
    row = _get_owned_run(conn, run_id, int(user["id"]))
    if str(row["status"]) != "completed":
        raise ApiError(409, "run_not_completed", "Run has not completed yet")

    spec = _ARTIFACTS.get(artifact)
    if spec is None:
        allowed = ", ".join(_ARTIFACTS)
        raise ApiError(422, "invalid_artifact", f"Invalid artifact. Allowed: {allowed}")

    filename, media_type = spec
    output_dir = Path(str(row["output_dir"]))
    file_path = output_dir / filename
    if not file_path.is_file():
        raise ApiError(404, "not_found", f"Artifact '{filename}' not found on disk")

    return FileResponse(path=file_path, filename=filename, media_type=media_type)


@router.post("/{run_id}/profile", status_code=202)
def profile_run(
    run_id: int,
    request: Request,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, int]:
    """Queue a clean-split profiling report job for a completed run."""
    user_id = int(user["id"])
    row = _get_owned_run(conn, run_id, user_id)
    if str(row["status"]) != "completed":
        raise ApiError(409, "run_not_completed", "Only completed runs can be profiled")

    cfg = PipelineConfig.model_validate_json(str(row["config_json"]))
    payload = {
        "dataset_id": int(row["dataset_id"]),
        "output_dir": str(row["output_dir"]),
        "target_column": cfg.target_column,
    }
    cur = conn.execute(
        """
        INSERT INTO jobs (user_id, kind, status, payload_json, run_id)
        VALUES (?, 'profile_clean', 'queued', ?, ?);
        """,
        (user_id, json.dumps(payload), run_id),
    )
    job_id = int(cur.lastrowid)
    log_event(
        conn,
        user_id=user_id,
        entity="job",
        entity_id=job_id,
        action="queued",
        message=f"Queued clean profile for run {run_id}",
    )
    conn.commit()

    request.app.state.worker.submit(job_id)
    return {"job_id": job_id}
