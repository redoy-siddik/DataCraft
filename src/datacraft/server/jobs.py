"""Single-worker background job queue and job status endpoint."""

from __future__ import annotations

import json
import logging
import queue
import threading
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter

from datacraft.engine.config import PipelineConfig
from datacraft.engine.pipeline import run_pipeline
from datacraft.engine.profiling import profile_clean_splits, profile_raw
from datacraft.paths import DataCraftPaths
from datacraft.server.auth import CurrentUser, DbConn
from datacraft.server.db import connect, log_event
from datacraft.server.errors import ApiError
from datacraft.server.logging_config import LOGGER_NAME

WorkerMode = Literal["threaded", "inline"]

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobWorker:
    """Executes pipeline and profiling jobs sequentially without holding DB locks."""

    def __init__(
        self,
        *,
        db_path: Path,
        paths: DataCraftPaths,
        mode: WorkerMode = "threaded",
    ) -> None:
        self._db_path = db_path
        self._paths = paths
        self._mode = mode
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._logger = logging.getLogger(LOGGER_NAME)

    def start(self) -> None:
        """Start the single daemon worker thread when running in threaded mode."""
        if self._mode != "threaded":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._loop,
            name="datacraft-job-worker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Signal the daemon worker thread to stop and wait briefly for exit."""
        if self._mode != "threaded" or self._thread is None:
            return
        self._queue.put(None)
        self._thread.join(timeout=5.0)
        self._thread = None

    def submit(self, job_id: int) -> None:
        """Enqueue ``job_id`` (or run synchronously when ``mode == 'inline'``)."""
        if self._mode == "inline":
            self._execute_job(job_id)
        else:
            self._queue.put(int(job_id))

    def _loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                self._queue.task_done()
                break
            try:
                self._execute_job(item)
            except Exception as exc:  # pragma: no cover - safety net for worker loop
                self._logger.exception("Unexpected worker error on job %s: %s", item, exc)
            finally:
                self._queue.task_done()

    def _execute_job(self, job_id: int) -> None:
        # Phase 1: claim job and mark running in a short transaction.
        conn = connect(self._db_path)
        try:
            job_row = conn.execute(
                """
                SELECT id, user_id, kind, status, payload_json, run_id
                FROM jobs
                WHERE id = ?;
                """,
                (job_id,),
            ).fetchone()
            if job_row is None or str(job_row["status"]) != "queued":
                return

            user_id = int(job_row["user_id"])
            kind = str(job_row["kind"])
            payload = json.loads(job_row["payload_json"] or "{}")
            run_id = int(job_row["run_id"]) if job_row["run_id"] is not None else None

            claim_cur = conn.execute(
                """
                UPDATE jobs
                SET status = 'running', started_at = datetime('now')
                WHERE id = ? AND status = 'queued';
                """,
                (job_id,),
            )
            if claim_cur.rowcount == 0:
                conn.rollback()
                return
            if kind == "pipeline" and run_id is not None:
                conn.execute(
                    """
                    UPDATE runs
                    SET status = 'running', started_at = datetime('now')
                    WHERE id = ? AND status = 'queued';
                    """,
                    (run_id,),
                )
            log_event(
                conn,
                user_id=user_id,
                entity="job",
                entity_id=job_id,
                action="running",
                message=f"Started {kind} job",
            )
            conn.commit()
        finally:
            conn.close()

        # Phase 2: execute engine work with NO open DB connection/transaction.
        try:
            if kind == "pipeline":
                if run_id is None:
                    raise ValueError("Pipeline job missing run_id")
                dataset_path = Path(str(payload["dataset_path"]))
                cfg = PipelineConfig.model_validate_json(str(payload["config_json"]))
                output_dir = self._paths.runs / f"run_{run_id}"
                run_res = run_pipeline(dataset_path, cfg, output_dir)
                result_data: dict[str, Any] = {
                    "run_id": run_id,
                    "train_rows": run_res.train_rows,
                    "test_rows": run_res.test_rows,
                }
                self._mark_pipeline_completed(
                    job_id=job_id,
                    user_id=user_id,
                    run_id=run_id,
                    output_dir=str(run_res.output_dir),
                    train_rows=run_res.train_rows,
                    test_rows=run_res.test_rows,
                    manifest_json=json.dumps(run_res.manifest, sort_keys=True),
                    result_data=result_data,
                )
            elif kind == "profile_raw":
                dataset_id = int(payload["dataset_id"])
                dataset_path = Path(str(payload["dataset_path"]))
                report_path = self._paths.reports / f"report_{job_id}.html"
                profile_raw(dataset_path, report_path)
                self._mark_profile_completed(
                    job_id=job_id,
                    user_id=user_id,
                    dataset_id=dataset_id,
                    run_id=None,
                    kind="raw",
                    report_path=report_path,
                )
            elif kind == "profile_clean":
                dataset_id = int(payload["dataset_id"])
                if run_id is None:
                    raise ValueError("Clean profile job missing run_id")
                output_dir = Path(str(payload["output_dir"]))
                target_column = str(payload["target_column"])
                report_path = self._paths.reports / f"report_{job_id}.html"
                profile_clean_splits(output_dir, target_column, report_path)
                self._mark_profile_completed(
                    job_id=job_id,
                    user_id=user_id,
                    dataset_id=dataset_id,
                    run_id=run_id,
                    kind="clean",
                    report_path=report_path,
                )
            else:
                raise ValueError(f"Unknown job kind: {kind}")
        except Exception as exc:
            self._logger.exception("Job %s (%s) failed: %s", job_id, kind, exc)
            self._mark_failed(
                job_id=job_id,
                user_id=user_id,
                kind=kind,
                run_id=run_id,
                error_message=str(exc),
            )

    def _mark_pipeline_completed(
        self,
        *,
        job_id: int,
        user_id: int,
        run_id: int,
        output_dir: str,
        train_rows: int,
        test_rows: int,
        manifest_json: str,
        result_data: dict[str, Any],
    ) -> None:
        conn = connect(self._db_path)
        try:
            conn.execute(
                """
                UPDATE runs
                SET status = 'completed',
                    train_rows = ?,
                    test_rows = ?,
                    output_dir = ?,
                    manifest_json = ?,
                    error_message = NULL,
                    finished_at = datetime('now')
                WHERE id = ?;
                """,
                (train_rows, test_rows, output_dir, manifest_json, run_id),
            )
            conn.execute(
                """
                UPDATE jobs
                SET status = 'completed',
                    result_json = ?,
                    error_message = NULL,
                    finished_at = datetime('now')
                WHERE id = ?;
                """,
                (json.dumps(result_data), job_id),
            )
            log_event(
                conn,
                user_id=user_id,
                entity="run",
                entity_id=run_id,
                action="completed",
                message=f"Run completed (train={train_rows}, test={test_rows})",
            )
            log_event(
                conn,
                user_id=user_id,
                entity="job",
                entity_id=job_id,
                action="completed",
                message="Pipeline job completed",
            )
            conn.commit()
        finally:
            conn.close()

    def _mark_profile_completed(
        self,
        *,
        job_id: int,
        user_id: int,
        dataset_id: int,
        run_id: int | None,
        kind: Literal["raw", "clean"],
        report_path: Path,
    ) -> None:
        conn = connect(self._db_path)
        try:
            cur = conn.execute(
                """
                INSERT INTO reports (user_id, dataset_id, run_id, kind, path)
                VALUES (?, ?, ?, ?, ?);
                """,
                (user_id, dataset_id, run_id, kind, str(report_path)),
            )
            report_id = int(cur.lastrowid)
            result_data = {
                "report_id": report_id,
                "report_url": f"/api/reports/{report_id}",
            }
            conn.execute(
                """
                UPDATE jobs
                SET status = 'completed',
                    report_id = ?,
                    result_json = ?,
                    error_message = NULL,
                    finished_at = datetime('now')
                WHERE id = ?;
                """,
                (report_id, json.dumps(result_data), job_id),
            )
            log_event(
                conn,
                user_id=user_id,
                entity="report",
                entity_id=report_id,
                action="created",
                message=f"Generated {kind} profile report",
            )
            log_event(
                conn,
                user_id=user_id,
                entity="job",
                entity_id=job_id,
                action="completed",
                message=f"Profile ({kind}) job completed",
            )
            conn.commit()
        finally:
            conn.close()

    def _mark_failed(
        self,
        *,
        job_id: int,
        user_id: int,
        kind: str,
        run_id: int | None,
        error_message: str,
    ) -> None:
        conn = connect(self._db_path)
        try:
            if kind == "pipeline" and run_id is not None:
                conn.execute(
                    """
                    UPDATE runs
                    SET status = 'failed',
                        error_message = ?,
                        finished_at = datetime('now')
                    WHERE id = ?;
                    """,
                    (error_message, run_id),
                )
                log_event(
                    conn,
                    user_id=user_id,
                    entity="run",
                    entity_id=run_id,
                    action="failed",
                    message=error_message,
                )
            conn.execute(
                """
                UPDATE jobs
                SET status = 'failed',
                    error_message = ?,
                    finished_at = datetime('now')
                WHERE id = ?;
                """,
                (error_message, job_id),
            )
            log_event(
                conn,
                user_id=user_id,
                entity="job",
                entity_id=job_id,
                action="failed",
                message=error_message,
            )
            conn.commit()
        finally:
            conn.close()


@router.get("/{job_id}")
def get_job(job_id: int, user: CurrentUser, conn: DbConn) -> dict[str, Any]:
    """Return owned job status and result payload for UI polling."""
    row = conn.execute(
        """
        SELECT id, kind, status, result_json, error_message, run_id, report_id,
               created_at, started_at, finished_at
        FROM jobs
        WHERE id = ? AND user_id = ?;
        """,
        (job_id, int(user["id"])),
    ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Job not found")

    result = json.loads(row["result_json"]) if row["result_json"] else None
    return {
        "id": int(row["id"]),
        "kind": str(row["kind"]),
        "status": str(row["status"]),
        "result": result,
        "error_message": row["error_message"],
        "run_id": int(row["run_id"]) if row["run_id"] is not None else None,
        "report_id": int(row["report_id"]) if row["report_id"] is not None else None,
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }
