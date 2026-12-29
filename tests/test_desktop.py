"""Unit tests for Phase 4 desktop helpers (non-GUI)."""

from __future__ import annotations

import base64
import http.server
import json
import socket
import threading
from pathlib import Path

from datacraft import __version__
from datacraft.desktop.shell import (
    DesktopApi,
    SingleInstanceLock,
    build_app_url,
    pick_port,
    purge_webview_cache_on_version_change,
    wait_for_health,
    write_runtime_json,
)
from datacraft.resources import (
    get_branding_dir,
    get_bundle_root,
    get_demo_data_dir,
    get_schema_sql_path,
    get_web_dir,
    is_frozen,
)


def test_resource_paths_dev_mode() -> None:
    assert is_frozen() is False
    root = get_bundle_root()
    assert (root / "pyproject.toml").is_file()
    assert (get_web_dir() / "index.html").is_file()
    assert (get_branding_dir() / "logo.jpg").is_file()
    assert get_schema_sql_path().is_file()
    assert (get_demo_data_dir() / "student_performance.csv").is_file()


def test_pick_port_falls_back_when_preferred_occupied() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        busy_port = int(occupied.getsockname()[1])

        chosen = pick_port("127.0.0.1", busy_port)
        assert chosen != busy_port
        assert chosen > 0


def test_write_runtime_json(tmp_path: Path) -> None:
    target = write_runtime_json(tmp_path, port=8765, pid=12345, version=__version__)
    assert target == tmp_path / "runtime.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data == {"port": 8765, "pid": 12345, "version": __version__}


def test_single_instance_lock_acquire_and_contention() -> None:
    unique_name = "Local\\DataCraft-TestMutex-Phase4-Unit"
    first = SingleInstanceLock(unique_name)
    second = SingleInstanceLock(unique_name)
    try:
        assert first.acquire() is True
        assert second.acquire() is False
        assert second.already_running is True
    finally:
        second.release()
        first.release()

    # Re-acquiring after release succeeds.
    third = SingleInstanceLock(unique_name)
    try:
        assert third.acquire() is True
    finally:
        third.release()


def test_wait_for_health_with_stub_server() -> None:
    class _HealthHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/api/health":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            del format, args

    httpd = http.server.HTTPServer(("127.0.0.1", 0), _HealthHandler)
    port = int(httpd.server_address[1])
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        assert wait_for_health(f"http://127.0.0.1:{port}/api/health", timeout=5.0) is True
    finally:
        httpd.shutdown()
        httpd.server_close()

    # Closed port times out cleanly.
    assert (
        wait_for_health(f"http://127.0.0.1:{port}/api/health", timeout=0.4, interval=0.1) is False
    )


def test_desktop_api_save_file_and_pick_folder(tmp_path: Path) -> None:
    payload = b"hello,datacraft\n1,2\n"
    data_b64 = base64.b64encode(payload).decode("ascii")

    class _FakeWindow:
        def __init__(self, result: object) -> None:
            self._result = result
            self.calls: list[tuple[object, dict[str, object]]] = []

        def create_file_dialog(self, dialog_type: object, **kwargs: object) -> object:
            self.calls.append((dialog_type, kwargs))
            return self._result

    api = DesktopApi()
    # Direct directory write sanitizes traversal components.
    saved = api.save_file("../../X_train.csv", data_b64, directory=str(tmp_path / "dl"))
    assert saved["saved"] is True
    out_path = Path(saved["path"])
    assert out_path == (tmp_path / "dl" / "X_train.csv")
    assert out_path.read_bytes() == payload

    # Cancel dialog -> saved=False.
    api.attach_window(_FakeWindow(None))
    cancelled = api.save_file("combined.csv", data_b64)
    assert cancelled == {"saved": False, "path": None}
    assert api.pick_folder() is None

    # Save dialog accepted -> writes bytes to chosen path.
    dialog_target = tmp_path / "picked" / "report.html"
    api.attach_window(_FakeWindow(str(dialog_target)))
    accepted = api.save_file("report.html", data_b64)
    assert accepted == {"saved": True, "path": str(dialog_target)}
    assert dialog_target.read_bytes() == payload

    # Folder dialog accepted -> returns path string.
    folder_target = tmp_path / "chosen_dir"
    api.attach_window(_FakeWindow((str(folder_target),)))
    assert api.pick_folder() == str(folder_target)


def test_build_app_url_includes_version() -> None:
    assert build_app_url(8765, version="0.1.3") == "http://127.0.0.1:8765/?v=0.1.3"
    assert build_app_url(50000) == f"http://127.0.0.1:50000/?v={__version__}"


def test_purge_webview_cache_only_removes_cache_dirs(tmp_path: Path) -> None:
    eb = tmp_path / "webview" / "EBWebView"
    default_profile = eb / "Default"
    # Cache dirs to remove:
    cache_dirs = [
        default_profile / "Cache",
        default_profile / "Code Cache",
        default_profile / "GPUCache",
        eb / "GPUCache",
    ]
    for d in cache_dirs:
        (d / "sub").mkdir(parents=True, exist_ok=True)
        (d / "sub" / "blob.bin").write_bytes(b"stale")

    # Sentinel user-state files that MUST survive:
    sentinels = [
        default_profile / "Network" / "Cookies",
        default_profile / "Local Storage" / "leveldb" / "000003.log",
        default_profile / "Session Storage" / "000001.log",
        default_profile / "Preferences",
    ]
    for f in sentinels:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("keep-me", encoding="utf-8")

    # Pre-seed old version marker.
    marker = tmp_path / "webview_version.txt"
    marker.write_text("0.1.2\n", encoding="utf-8")

    purged = purge_webview_cache_on_version_change(tmp_path, current_version="0.1.3")
    assert len(purged) == 4
    for d in cache_dirs:
        assert not d.exists(), f"Cache dir should have been purged: {d}"
    for f in sentinels:
        assert f.is_file(), f"Sentinel file must survive: {f}"
        assert f.read_text(encoding="utf-8") == "keep-me"
    assert marker.read_text(encoding="utf-8").strip() == "0.1.3"

    # Second call with same version is an idempotent no-op.
    (default_profile / "Cache").mkdir(parents=True, exist_ok=True)
    purged_again = purge_webview_cache_on_version_change(tmp_path, current_version="0.1.3")
    assert purged_again == []
    assert (default_profile / "Cache").is_dir()


def test_version_bumped_to_0_1_3() -> None:
    assert __version__ == "0.1.3"
