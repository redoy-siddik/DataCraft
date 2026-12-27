"""Dataset upload, inspection, profiling, listing, and cascading deletion routes."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd
from fastapi import APIRouter, File, Request, UploadFile

from datacraft.engine.io import SUPPORTED_FORMATS, read_dataset
from datacraft.server.auth import CurrentUser, DbConn
from datacraft.server.db import log_event
from datacraft.server.errors import ApiError

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

_UPLOAD_CHUNK_BYTES = 1024 * 1024
_ALLOWED_EXTENSIONS = {f".{fmt}" for fmt in SUPPORTED_FORMATS}


def _serialize_dataset(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "original_name": str(row["original_name"]),
        "stored_name": str(row["stored_name"]),
        "file_type": str(row["file_type"]),
        "size_bytes": int(row["size_bytes"]),
        "sha256": str(row["sha256"]),
        "uploaded_at": str(row["uploaded_at"]),
    }


def _get_owned_dataset(
    conn: sqlite3.Connection,
    dataset_id: int,
    user_id: int,
) -> sqlite3.Row:
    row = conn.execute(
        """
        SELECT id, user_id, original_name, stored_name, file_type, size_bytes, sha256, uploaded_at
        FROM datasets
        WHERE id = ? AND user_id = ?;
        """,
        (dataset_id, user_id),
    ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Dataset not found")
    return row


@router.post("", status_code=201)
async def upload_dataset(
    request: Request,
    user: CurrentUser,
    conn: DbConn,
    file: UploadFile = File(...),  # noqa: B008
) -> dict[str, Any]:
    """Stream-upload a dataset file with extension allowlist, size cap, and SHA-256."""
    original_name = Path(file.filename or "").name
    ext = Path(original_name).suffix.lower()

    if ext == ".xls":
        raise ApiError(422, "unsupported_format", "Legacy .xls is not supported; convert to .xlsx")
    if ext not in _ALLOWED_EXTENSIONS:
        supported = ", ".join(SUPPORTED_FORMATS)
        raise ApiError(
            422,
            "unsupported_format",
            f"Unsupported file type '{ext or '(none)'}'. Supported: {supported}",
        )

    stored_name = f"{uuid4().hex}{ext}"
    uploads_raw: Path = request.app.state.paths.uploads_raw
    dest_path = uploads_raw / stored_name
    max_bytes: int = request.app.state.settings.max_upload_bytes

    digest = hashlib.sha256()
    size_bytes = 0
    try:
        with dest_path.open("wb") as handle:
            while chunk := await file.read(_UPLOAD_CHUNK_BYTES):
                size_bytes += len(chunk)
                if size_bytes > max_bytes:
                    handle.close()
                    dest_path.unlink(missing_ok=True)
                    max_mb = request.app.state.settings.max_upload_mb
                    raise ApiError(
                        413,
                        "file_too_large",
                        f"Upload exceeds maximum allowed size of {max_mb} MB",
                    )
                digest.update(chunk)
                handle.write(chunk)
    except ApiError:
        raise
    except OSError as exc:
        dest_path.unlink(missing_ok=True)
        raise ApiError(500, "storage_error", f"Failed to store uploaded file: {exc}") from exc
    finally:
        await file.close()

    if size_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise ApiError(422, "empty_file", "Uploaded file is empty")

    sha256_hex = digest.hexdigest()
    file_type = ext.lstrip(".")
    user_id = int(user["id"])

    cur = conn.execute(
        """
        INSERT INTO datasets (user_id, original_name, stored_name, file_type, size_bytes, sha256)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (user_id, original_name, stored_name, file_type, size_bytes, sha256_hex),
    )
    dataset_id = int(cur.lastrowid)
    log_event(
        conn,
        user_id=user_id,
        entity="dataset",
        entity_id=dataset_id,
        action="upload",
        message=f"Uploaded '{original_name}' ({size_bytes} bytes)",
    )
    conn.commit()

    row = _get_owned_dataset(conn, dataset_id, user_id)
    return _serialize_dataset(row)


@router.get("")
def list_datasets(user: CurrentUser, conn: DbConn) -> dict[str, Any]:
    """List all datasets owned by the authenticated user."""
    rows = conn.execute(
        """
        SELECT id, original_name, stored_name, file_type, size_bytes, sha256, uploaded_at
        FROM datasets
        WHERE user_id = ?
        ORDER BY id DESC;
        """,
        (int(user["id"]),),
    ).fetchall()
    return {"items": [_serialize_dataset(row) for row in rows]}


@router.get("/{dataset_id}")
def get_dataset(dataset_id: int, user: CurrentUser, conn: DbConn) -> dict[str, Any]:
    """Return metadata for a single owned dataset."""
    row = _get_owned_dataset(conn, dataset_id, int(user["id"]))
    return _serialize_dataset(row)


@router.get("/{dataset_id}/info")
def get_dataset_info(
    dataset_id: int,
    request: Request,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, Any]:
    """Inspect schema, missing counts, and unique counts using the engine reader."""
    row = _get_owned_dataset(conn, dataset_id, int(user["id"]))
    raw_path: Path = request.app.state.paths.uploads_raw / str(row["stored_name"])
    try:
        df = read_dataset(raw_path)
    except ValueError as exc:
        raise ApiError(422, "dataset_parse_error", str(exc)) from exc

    missing_counts = df.isna().sum()
    columns: list[dict[str, Any]] = []
    for col in df.columns:
        series = df[col]
        is_num = bool(
            pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
        )
        columns.append(
            {
                "name": str(col),
                "type": "numerical" if is_num else "categorical",
                "missing": int(missing_counts[col]),
                "nunique": int(series.nunique(dropna=True)),
            }
        )

    return {
        "columns": columns,
        "row_count": int(len(df)),
        "has_missing": bool((missing_counts > 0).any()),
    }


@router.post("/{dataset_id}/profile", status_code=202)
def profile_dataset(
    dataset_id: int,
    request: Request,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, int]:
    """Queue a raw dataset profiling report job."""
    user_id = int(user["id"])
    row = _get_owned_dataset(conn, dataset_id, user_id)
    raw_path: Path = request.app.state.paths.uploads_raw / str(row["stored_name"])
    payload = {
        "dataset_id": dataset_id,
        "dataset_path": str(raw_path),
    }

    cur = conn.execute(
        """
        INSERT INTO jobs (user_id, kind, status, payload_json)
        VALUES (?, 'profile_raw', 'queued', ?);
        """,
        (user_id, json.dumps(payload)),
    )
    job_id = int(cur.lastrowid)
    log_event(
        conn,
        user_id=user_id,
        entity="job",
        entity_id=job_id,
        action="queued",
        message=f"Queued raw profile for dataset {dataset_id}",
    )
    conn.commit()

    request.app.state.worker.submit(job_id)
    return {"job_id": job_id}


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: int,
    request: Request,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, str]:
    """Cascade-delete an owned dataset and remove its raw file, run dirs, and reports."""
    user_id = int(user["id"])
    row = _get_owned_dataset(conn, dataset_id, user_id)
    uploads_raw: Path = request.app.state.paths.uploads_raw

    run_rows = conn.execute(
        "SELECT output_dir FROM runs WHERE dataset_id = ? AND user_id = ?;",
        (dataset_id, user_id),
    ).fetchall()
    report_rows = conn.execute(
        "SELECT path FROM reports WHERE dataset_id = ? AND user_id = ?;",
        (dataset_id, user_id),
    ).fetchall()

    raw_file = uploads_raw / str(row["stored_name"])
    run_dirs = [Path(str(r["output_dir"])) for r in run_rows if r["output_dir"]]
    report_files = [Path(str(r["path"])) for r in report_rows if r["path"]]

    conn.execute("DELETE FROM datasets WHERE id = ? AND user_id = ?;", (dataset_id, user_id))
    log_event(
        conn,
        user_id=user_id,
        entity="dataset",
        entity_id=dataset_id,
        action="deleted",
        message=f"Deleted dataset '{row['original_name']}' and associated artifacts",
    )
    conn.commit()

    raw_file.unlink(missing_ok=True)
    for run_dir in run_dirs:
        shutil.rmtree(run_dir, ignore_errors=True)
    for report_file in report_files:
        report_file.unlink(missing_ok=True)

    return {"status": "deleted"}
