"""Cross-user ownership isolation tests (other user always receives 404)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from datacraft.server.app import create_app

from .conftest import make_user_client


def test_user_b_gets_404_on_all_user_a_resources(fixtures_dir: Path) -> None:
    app = create_app(worker_mode="inline")
    with TestClient(app):
        alice = make_user_client(app, "alice_iso")
        bob = make_user_client(app, "bob_iso")
        try:
            # Alice uploads dataset, runs pipeline, and generates raw profile.
            up = alice.upload_csv(fixtures_dir / "regression.csv")
            assert up.status_code == 201
            ds_id = up.json()["id"]

            run_resp = alice.post(
                "/api/runs",
                json={
                    "dataset_id": ds_id,
                    "config": {"target_column": "price", "stratify": False},
                },
            )
            assert run_resp.status_code == 202
            run_id = run_resp.json()["run_id"]
            job_id = run_resp.json()["job_id"]

            prof_resp = alice.post(f"/api/datasets/{ds_id}/profile")
            assert prof_resp.status_code == 202
            prof_job = alice.get(f"/api/jobs/{prof_resp.json()['job_id']}").json()
            report_id = prof_job["report_id"]
            assert report_id is not None

            # Bob must get 404 (never 403) on every single resource belonging to Alice.
            assert bob.get(f"/api/datasets/{ds_id}").status_code == 404
            assert bob.get(f"/api/datasets/{ds_id}/info").status_code == 404
            assert bob.delete(f"/api/datasets/{ds_id}").status_code == 404
            assert bob.post(f"/api/datasets/{ds_id}/profile").status_code == 404
            assert (
                bob.post(
                    "/api/runs",
                    json={"dataset_id": ds_id, "config": {"target_column": "price"}},
                ).status_code
                == 404
            )
            assert bob.get(f"/api/runs/{run_id}").status_code == 404
            assert bob.delete(f"/api/runs/{run_id}").status_code == 404
            assert bob.get(f"/api/runs/{run_id}/download?artifact=combined").status_code == 404
            assert bob.post(f"/api/runs/{run_id}/profile").status_code == 404
            assert bob.get(f"/api/jobs/{job_id}").status_code == 404
            assert bob.get(f"/api/reports/{report_id}").status_code == 404
        finally:
            alice.raw.__exit__(None, None, None)
            bob.raw.__exit__(None, None, None)
