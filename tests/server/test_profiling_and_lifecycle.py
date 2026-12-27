"""Tests for profiling CSP sandbox, cascading file deletion, recovery, and threaded worker."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from datacraft.server.app import create_app
from datacraft.server.db import INTERRUPTED_MESSAGE, connect

from .conftest import CsrfClient


def test_profiling_reports_csp_and_cascades(
    app_client: CsrfClient,
    fixtures_dir: Path,
) -> None:
    assert app_client.register("profiler").status_code == 201
    ds = app_client.upload_csv(fixtures_dir / "regression.csv").json()
    ds_id = ds["id"]
    raw_file = Path(app_client.raw.app.state.paths.uploads_raw) / ds["stored_name"]

    raw_prof = app_client.post(f"/api/datasets/{ds_id}/profile")
    assert raw_prof.status_code == 202
    raw_job = app_client.get(f"/api/jobs/{raw_prof.json()['job_id']}").json()
    assert raw_job["status"] == "completed"
    raw_report_id = raw_job["report_id"]

    raw_html_resp = app_client.get(f"/api/reports/{raw_report_id}")
    assert raw_html_resp.status_code == 200
    csp = raw_html_resp.headers["content-security-policy"]
    assert "sandbox" in csp
    assert "allow-scripts" in csp
    assert "allow-popups" in csp
    assert "allow-same-origin" not in csp
    assert raw_html_resp.headers["x-content-type-options"] == "nosniff"

    # Pipeline run + clean profile.
    run_id = app_client.post(
        "/api/runs",
        json={"dataset_id": ds_id, "config": {"target_column": "price", "stratify": False}},
    ).json()["run_id"]
    run_dir = Path(app_client.raw.app.state.paths.runs) / f"run_{run_id}"
    assert run_dir.is_dir()

    clean_prof = app_client.post(f"/api/runs/{run_id}/profile")
    assert clean_prof.status_code == 202
    clean_job = app_client.get(f"/api/jobs/{clean_prof.json()['job_id']}").json()
    assert clean_job["status"] == "completed"
    clean_report_id = clean_job["report_id"]
    clean_report_path = (
        Path(app_client.raw.app.state.paths.reports) / f"report_{clean_prof.json()['job_id']}.html"
    )
    raw_report_path = (
        Path(app_client.raw.app.state.paths.reports) / f"report_{raw_prof.json()['job_id']}.html"
    )
    assert raw_report_path.is_file()
    assert clean_report_path.is_file()

    reports_list = app_client.get(f"/api/reports?dataset_id={ds_id}").json()["items"]
    assert {r["id"] for r in reports_list} == {raw_report_id, clean_report_id}

    # Deleting dataset cascades DB rows and removes raw file, run dir, and reports.
    assert app_client.delete(f"/api/datasets/{ds_id}").status_code == 200
    assert not raw_file.exists()
    assert not run_dir.exists()
    assert not raw_report_path.exists()
    assert not clean_report_path.exists()


def test_account_delete_removes_all_user_files(
    app_client: CsrfClient,
    fixtures_dir: Path,
) -> None:
    assert app_client.register("leaver").status_code == 201
    ds = app_client.upload_csv(fixtures_dir / "regression.csv").json()
    raw_file = Path(app_client.raw.app.state.paths.uploads_raw) / ds["stored_name"]
    run_id = app_client.post(
        "/api/runs",
        json={"dataset_id": ds["id"], "config": {"target_column": "price", "stratify": False}},
    ).json()["run_id"]
    run_dir = Path(app_client.raw.app.state.paths.runs) / f"run_{run_id}"
    assert raw_file.exists()
    assert run_dir.is_dir()

    assert app_client.delete("/api/auth/me").status_code == 200
    assert not raw_file.exists()
    assert not run_dir.exists()
    assert app_client.get("/api/auth/me").status_code == 401


def test_startup_recovery_marks_stuck_jobs_and_runs_failed(datacraft_home: Path) -> None:
    db_path = datacraft_home.resolve() / "datacraft.db"
    conn = connect(db_path)
    try:
        uid = conn.execute(
            "INSERT INTO users (username, password_hash) VALUES ('recuser', 'hash');"
        ).lastrowid
        ds_id = conn.execute(
            """
            INSERT INTO datasets (
                user_id, original_name, stored_name, file_type, size_bytes, sha256
            )
            VALUES (?, 'a.csv', 'a.csv', 'csv', 10, 'abc');
            """,
            (uid,),
        ).lastrowid
        run_id = conn.execute(
            """
            INSERT INTO runs (dataset_id, user_id, config_json, status)
            VALUES (?, ?, '{}', 'running');
            """,
            (ds_id, uid),
        ).lastrowid
        job_id = conn.execute(
            """
            INSERT INTO jobs (user_id, kind, status, run_id)
            VALUES (?, 'pipeline', 'queued', ?);
            """,
            (uid, run_id),
        ).lastrowid
        conn.commit()
    finally:
        conn.close()

    with TestClient(create_app(worker_mode="inline")):
        pass

    check = connect(db_path)
    try:
        run_row = check.execute(
            "SELECT status, error_message FROM runs WHERE id = ?;",
            (run_id,),
        ).fetchone()
        job_row = check.execute(
            "SELECT status, error_message FROM jobs WHERE id = ?;",
            (job_id,),
        ).fetchone()
        assert run_row["status"] == "failed"
        assert run_row["error_message"] == INTERRUPTED_MESSAGE
        assert job_row["status"] == "failed"
        assert job_row["error_message"] == INTERRUPTED_MESSAGE
    finally:
        check.close()


def test_threaded_worker_smoke(fixtures_dir: Path) -> None:
    with TestClient(create_app(worker_mode="threaded")) as raw:
        client = CsrfClient(raw)
        client.prime_csrf()
        assert client.register("threadeduser").status_code == 201
        ds_id = client.upload_csv(fixtures_dir / "regression.csv").json()["id"]
        resp = client.post(
            "/api/runs",
            json={"dataset_id": ds_id, "config": {"target_column": "price", "stratify": False}},
        )
        assert resp.status_code == 202
        job_id = resp.json()["job_id"]

        deadline = time.monotonic() + 15.0
        status = "queued"
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{job_id}").json()
            status = job["status"]
            if status in ("completed", "failed"):
                break
            time.sleep(0.05)
        assert status == "completed"
