"""Bundled synthetic teaching datasets (list + import into user account)."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel

from datacraft.resources import get_demo_data_dir
from datacraft.server.auth import CurrentUser, DbConn
from datacraft.server.db import log_event
from datacraft.server.errors import ApiError
from datacraft.server.routers.datasets import _get_owned_dataset, _serialize_dataset

router = APIRouter(tags=["demos"])

DEMO_DATA_DIR = get_demo_data_dir()

DEMO_CATALOG: dict[str, dict[str, Any]] = {
    "student_performance": {
        "id": "student_performance",
        "name": "Student Performance",
        "filename": "student_performance.csv",
        "task": "classification",
        "target_column": "passed",
        "description": (
            "Synthetic teaching dataset with missing values, duplicate rows, and "
            "mixed-case categories — great for practicing Stage 1 cleanup and encoding."
        ),
        "teaching_dataset": True,
    },
    "house_prices": {
        "id": "house_prices",
        "name": "House Prices",
        "filename": "house_prices.csv",
        "task": "regression",
        "target_column": "price",
        "description": (
            "Synthetic teaching dataset with a right-skewed regression target and "
            "mixed numeric/categorical features — ideal for log transforms and scaling."
        ),
        "teaching_dataset": True,
    },
    "telecom_churn": {
        "id": "telecom_churn",
        "name": "Telecom Churn",
        "filename": "telecom_churn.csv",
        "task": "classification",
        "target_column": "churn",
        "description": (
            "Synthetic teaching dataset with multiple categorical columns and mild "
            "class imbalance — highlights stratified splits and one-hot encoding."
        ),
        "teaching_dataset": True,
    },
}


class ImportDemoRequest(BaseModel):
    """Request body for copying a bundled demo CSV into the user's datasets."""

    demo_id: str


def _row_count(path: Path) -> int:
    with path.open("r", encoding="utf-8") as handle:
        return max(0, sum(1 for _ in handle) - 1)


@router.get("/api/demos")
def list_demos() -> dict[str, Any]:
    """Return metadata for the bundled synthetic teaching datasets."""
    items: list[dict[str, Any]] = []
    for meta in DEMO_CATALOG.values():
        src = DEMO_DATA_DIR / str(meta["filename"])
        rows = _row_count(src) if src.is_file() else 0
        items.append({**meta, "rows": rows})
    return {"items": items}


@router.post("/api/datasets/demo", status_code=201)
def import_demo_dataset(
    body: ImportDemoRequest,
    request: Request,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, Any]:
    """Copy a bundled synthetic teaching dataset into the authenticated user's account."""
    meta = DEMO_CATALOG.get(body.demo_id)
    if meta is None:
        raise ApiError(404, "not_found", f"Demo dataset '{body.demo_id}' not found")

    src = DEMO_DATA_DIR / str(meta["filename"])
    if not src.is_file():
        raise ApiError(404, "not_found", f"Bundled demo file missing: {meta['filename']}")

    uploads_raw: Path = request.app.state.paths.uploads_raw
    stored_name = f"{uuid4().hex}.csv"
    dest = uploads_raw / stored_name
    shutil.copyfile(src, dest)

    data = dest.read_bytes()
    size_bytes = len(data)
    sha256_hex = hashlib.sha256(data).hexdigest()
    original_name = str(meta["filename"])
    user_id = int(user["id"])

    cur = conn.execute(
        """
        INSERT INTO datasets (user_id, original_name, stored_name, file_type, size_bytes, sha256)
        VALUES (?, ?, ?, 'csv', ?, ?);
        """,
        (user_id, original_name, stored_name, size_bytes, sha256_hex),
    )
    dataset_id = int(cur.lastrowid)
    log_event(
        conn,
        user_id=user_id,
        entity="dataset",
        entity_id=dataset_id,
        action="import_demo",
        message=f"Imported teaching dataset '{body.demo_id}' ({size_bytes} bytes)",
    )
    conn.commit()

    row = _get_owned_dataset(conn, dataset_id, user_id)
    return _serialize_dataset(row)
