"""Tests for static web assets, HTML CSP, offline purity, and demo dataset endpoints."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from datacraft import __version__
from datacraft.server.app import APP_CSP
from datacraft.server.routers.demos import DEMO_DATA_DIR
from datacraft.server.routers.reports import REPORT_CSP

from .conftest import CsrfClient


def test_static_web_assets_and_html_csp(app_client: CsrfClient) -> None:
    index = app_client.get("/")
    assert index.status_code == 200
    assert "text/html" in index.headers["content-type"]
    assert index.headers["content-security-policy"] == APP_CSP
    assert index.headers["x-content-type-options"] == "nosniff"
    assert index.headers["cache-control"] == "no-store"
    assert index.headers["pragma"] == "no-cache"
    assert index.headers["expires"] == "0"
    assert "DataCraft" in index.text
    assert f"/assets/js/main.js?v={__version__}" in index.text
    assert f"/assets/css/tokens.css?v={__version__}" in index.text
    # Every CSS/JS reference in served index.html must carry ?v=<version>.
    for match in re.finditer(r'(?:href|src)="(/assets/[^"]+\.(?:css|js)[^"]*)"', index.text):
        assert f"?v={__version__}" in match.group(1), f"Unbusted asset ref: {match.group(1)}"

    # Dynamic version beacon for self-healing stale WebView2 caches.
    ver_js = app_client.get("/assets/js/version.js")
    assert ver_js.status_code == 200
    assert ver_js.headers["cache-control"] == "no-cache"
    assert f'export const UI_VERSION = "{__version__}";' in ver_js.text

    for asset in (
        "/assets/css/tokens.css",
        "/assets/css/base.css",
        "/assets/css/layout.css",
        "/assets/css/components.css",
        "/assets/css/wizard.css",
        "/assets/js/main.js",
        "/assets/js/api.js",
        "/assets/js/downloads.js",
        "/assets/js/review_summary.js",
        "/assets/js/views/report_viewer.js",
        "/assets/js/views/wizard.js",
        "/branding/logo.jpg",
    ):
        resp = app_client.get(asset)
        assert resp.status_code == 200, f"Asset failed: {asset}"
        if asset.startswith("/assets/"):
            assert resp.headers["cache-control"] == "no-cache"
            assert "etag" in resp.headers

    # ES module imports inside served JS also carry ?v=<version> to defeat stale WebView2 caches.
    main_js = app_client.get("/assets/js/main.js")
    assert f'./views/wizard.js?v={__version__}' in main_js.text
    not_mod = app_client.get(
        "/assets/js/main.js",
        headers={"If-None-Match": main_js.headers["etag"]},
    )
    assert not_mod.status_code == 304

    # Served wizard.js carries the split numeric input marker.
    wizard_js = app_client.get("/assets/js/views/wizard.js")
    assert 'id="split-num"' in wizard_js.text


def test_web_bundle_has_zero_cdn_or_inline_scripts() -> None:
    web_root = Path(__file__).resolve().parents[2] / "web"
    external_url_re = re.compile(r"https?://", re.IGNORECASE)
    inline_script_re = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.IGNORECASE)

    for path in web_root.rglob("*"):
        if path.suffix not in {".html", ".css", ".js"}:
            continue
        content = path.read_text(encoding="utf-8")
        assert not external_url_re.search(content), f"External URL found in {path}"
        if path.suffix == ".html":
            assert not inline_script_re.search(content), f"Inline script found in {path}"


def test_report_keeps_sandbox_csp_not_app_csp(app_client: CsrfClient) -> None:
    assert app_client.register("cspuser").status_code == 201
    demo_ds = app_client.post("/api/datasets/demo", json={"demo_id": "house_prices"}).json()
    prof = app_client.post(f"/api/datasets/{demo_ds['id']}/profile")
    assert prof.status_code == 202
    job = app_client.get(f"/api/jobs/{prof.json()['job_id']}").json()
    assert job["status"] == "completed"

    report = app_client.get(f"/api/reports/{job['report_id']}")
    assert report.status_code == 200
    assert report.headers["content-security-policy"] == REPORT_CSP
    assert "allow-same-origin" not in report.headers["content-security-policy"]


def test_demos_list_and_import_flow(app_client: CsrfClient) -> None:
    listing = app_client.get("/api/demos")
    assert listing.status_code == 200
    items = listing.json()["items"]
    ids = {item["id"] for item in items}
    assert ids == {"student_performance", "house_prices", "telecom_churn"}
    assert all(item["teaching_dataset"] is True for item in items)
    assert all(item["rows"] >= 150 for item in items)

    assert app_client.register("demouser").status_code == 201

    imported = app_client.post("/api/datasets/demo", json={"demo_id": "student_performance"})
    assert imported.status_code == 201
    ds = imported.json()
    bundled_bytes = (DEMO_DATA_DIR / "student_performance.csv").read_bytes()
    assert ds["sha256"] == hashlib.sha256(bundled_bytes).hexdigest()
    assert ds["size_bytes"] == len(bundled_bytes)

    info = app_client.get(f"/api/datasets/{ds['id']}/info")
    assert info.status_code == 200
    assert info.json()["row_count"] >= 200
    assert info.json()["has_missing"] is True

    missing = app_client.post("/api/datasets/demo", json={"demo_id": "does_not_exist"})
    assert missing.status_code == 404


def test_review_summary_module_exports_pure_builder() -> None:
    web_js = Path(__file__).resolve().parents[2] / "web" / "assets" / "js"
    review_js = (web_js / "review_summary.js").read_text(encoding="utf-8")
    wizard_js = (web_js / "views" / "wizard.js").read_text(encoding="utf-8")
    run_detail_js = (web_js / "views" / "run_detail.js").read_text(encoding="utf-8")

    assert "export function buildReviewSections" in review_js
    assert "export function renderReviewSummaryHtml" in review_js
    assert "Raw JSON (advanced)" in review_js
    # All 9 steps covered.
    for section_title in (
        "1. Quality",
        "2. Deleted Columns",
        "3. Target Column",
        "4. Train / Test Split",
        "5. Outliers",
        "6. Encoding",
        "7. Scaling",
        "8. Feature Selection",
        "9. Target Handling",
    ):
        assert section_title in review_js

    # Every PipelineConfig field must appear in review_summary.js.
    from datacraft.engine.config import PipelineConfig

    for field_name in PipelineConfig.model_fields:
        assert field_name in review_js, f"Missing config field in review_summary.js: {field_name}"

    # Details element must NOT have the open attribute.
    details_tags = re.findall(r"<details\b[^>]*>", review_js)
    assert len(details_tags) == 1
    assert not re.search(r"\bopen\b", details_tags[0], re.IGNORECASE)

    # Zero raw JSON <pre> rendered outside <details>.
    outside_details = re.sub(r"<details\b.*?</details>", "", review_js, flags=re.DOTALL)
    assert "<pre" not in outside_details
    assert "<pre" not in wizard_js
    assert "<pre" not in run_detail_js
    assert "renderReviewSummaryHtml(" in wizard_js
    assert "renderReviewSummaryHtml(" in run_detail_js
    assert "Canonical Configuration" not in run_detail_js
    # Never uses raw template insertion without escapeFn.
    assert "escapeFn(" in review_js


def test_installer_iss_forces_overwrite_with_ignoreversion() -> None:
    iss_path = Path(__file__).resolve().parents[2] / "packaging" / "installer.iss"
    iss_text = iss_path.read_text(encoding="utf-8")
    in_files = False
    file_lines: list[str] = []
    for raw_line in iss_text.splitlines():
        line = raw_line.strip()
        if line.startswith("[") and line.endswith("]"):
            in_files = line.lower() == "[files]"
            continue
        if in_files and line.startswith("Source:"):
            file_lines.append(line)

    assert len(file_lines) >= 1
    for line in file_lines:
        assert "ignoreversion" in line, f"Missing ignoreversion flag on: {line}"
    app_line = next(line for line in file_lines if r"dist\DataCraft\*" in line)
    assert "recursesubdirs" in app_line
    assert "createallsubdirs" in app_line
