"""Tests for dataset uploads, inspection, run lifecycle, downloads, and summaries."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from datacraft.engine.config import FeatureSelectionConfig, PipelineConfig
from datacraft.server.app import create_app
from datacraft.server.summary import summarize_config

from .conftest import CsrfClient


def test_upload_validation_sha256_and_info(
    app_client: CsrfClient,
    fixtures_dir: Path,
) -> None:
    assert app_client.register("uploader").status_code == 201

    csv_path = fixtures_dir / "messy_classification.csv"
    up = app_client.upload_csv(csv_path)
    assert up.status_code == 201
    data = up.json()
    expected_sha = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    assert data["sha256"] == expected_sha
    assert data["file_type"] == "csv"

    # Info endpoint.
    info = app_client.get(f"/api/datasets/{data['id']}/info")
    assert info.status_code == 200
    payload = info.json()
    assert payload["row_count"] == 10
    assert payload["has_missing"] is True
    cols_by_name = {c["name"]: c for c in payload["columns"]}
    assert cols_by_name["income"]["type"] == "numerical"
    assert cols_by_name["income"]["missing"] == 1
    assert cols_by_name["city"]["type"] == "categorical"
    assert cols_by_name["city"]["nunique"] >= 4

    # Bad extensions rejected with 422.
    bad_xls = app_client.post(
        "/api/datasets",
        files={"file": ("legacy.xls", b"dummy", "application/vnd.ms-excel")},
    )
    assert bad_xls.status_code == 422

    bad_xml = app_client.post(
        "/api/datasets",
        files={"file": ("bad.xml", b"<a/>", "application/xml")},
    )
    assert bad_xml.status_code == 422


def test_upload_oversize_returns_413_and_cleans_up(
    datacraft_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATACRAFT_MAX_UPLOAD_MB", "1")
    with TestClient(create_app(worker_mode="inline")) as raw:
        client = CsrfClient(raw)
        client.prime_csrf()
        assert client.register("biguploader").status_code == 201

        big_bytes = b"a,b\n" + (b"1,2\n" * 300_000)  # > 1 MB
        resp = client.post(
            "/api/datasets",
            files={"file": ("big.csv", big_bytes, "text/csv")},
        )
        assert resp.status_code == 413
        assert resp.json()["error"]["code"] == "file_too_large"

        raw_dir = datacraft_home.resolve() / "uploads" / "raw"
        assert list(raw_dir.iterdir()) == []


def test_run_lifecycle_downloads_and_failure_gate(
    app_client: CsrfClient,
    fixtures_dir: Path,
) -> None:
    assert app_client.register("runner").status_code == 201
    ds_id = app_client.upload_csv(fixtures_dir / "messy_classification.csv").json()["id"]

    # Invalid config (target in delete_columns) -> 422 with field errors.
    bad_run = app_client.post(
        "/api/runs",
        json={
            "dataset_id": ds_id,
            "config": {"target_column": "label", "delete_columns": ["label"]},
        },
    )
    assert bad_run.status_code == 422
    assert bad_run.json()["error"]["code"] == "invalid_config"
    assert bad_run.json()["error"]["fields"]

    # Valid run completes inline and produces downloadable artifacts matching disk.
    ok_run = app_client.post(
        "/api/runs",
        json={
            "dataset_id": ds_id,
            "config": {
                "target_column": "label",
                "delete_columns": ["id"],
                "missing_values": {"income": "median", "city": "mode"},
                "case_normalization": {"city": "lower"},
                "onehot_columns": ["city"],
                "minmax_columns": ["income"],
                "target_handling": "label",
                "feature_selection": {
                    "enabled": True,
                    "method": "rfe",
                    "target_count": 2,
                    "rfe_estimator": "linear",
                },
            },
        },
    )
    assert ok_run.status_code == 202
    run_id = ok_run.json()["run_id"]
    job_id = ok_run.json()["job_id"]

    job = app_client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "completed"
    assert job["result"]["run_id"] == run_id

    detail = app_client.get(f"/api/runs/{run_id}").json()
    assert detail["status"] == "completed"
    assert "RFE" in detail["summary"]
    assert detail["manifest"] is not None

    history = app_client.get("/api/runs?page=1&limit=10").json()
    assert history["total"] == 1
    assert "RFE" in history["items"][0]["summary"]

    run_dir = Path(app_client.raw.app.state.paths.runs) / f"run_{run_id}"
    artifact_map = {
        "combined": "combined.csv",
        "separated": "separated.zip",
        "X_train": "X_train.csv",
        "X_test": "X_test.csv",
        "y_train": "y_train.csv",
        "y_test": "y_test.csv",
    }
    for key, filename in artifact_map.items():
        dl = app_client.get(f"/api/runs/{run_id}/download?artifact={key}")
        assert dl.status_code == 200
        assert dl.content == (run_dir / filename).read_bytes()

    # nan_heavy + none -> run fails with guidance message.
    nan_ds = app_client.upload_csv(fixtures_dir / "nan_heavy.csv").json()["id"]
    fail_run = app_client.post(
        "/api/runs",
        json={
            "dataset_id": nan_ds,
            "config": {"target_column": "target", "missing_values": {"a": "none", "b": "none"}},
        },
    )
    assert fail_run.status_code == 202
    failed_detail = app_client.get(f"/api/runs/{fail_run.json()['run_id']}").json()
    assert failed_detail["status"] == "failed"
    assert "mean/median/mode" in failed_detail["error_message"]


def test_summary_labels_rfe_and_pso_correctly() -> None:
    rfe_cfg = PipelineConfig(
        target_column="y",
        feature_selection=FeatureSelectionConfig(
            enabled=True,
            method="rfe",
            target_count=3,
            rfe_step=1,
            rfe_estimator="rf",
        ),
    )
    rfe_text = summarize_config(rfe_cfg)
    assert "RFE" in rfe_text
    assert "PSO" not in rfe_text

    hybrid_cfg = PipelineConfig(
        target_column="y",
        feature_selection=FeatureSelectionConfig(enabled=True, method="hybrid"),
    )
    assert "Hybrid PSO" in summarize_config(hybrid_cfg)

    std_cfg = PipelineConfig(
        target_column="y",
        feature_selection=FeatureSelectionConfig(enabled=True, method="standard"),
    )
    assert "Standard PSO" in summarize_config(std_cfg)
