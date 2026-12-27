"""Unit tests for Phase 4 desktop helpers (non-GUI)."""

from __future__ import annotations

import http.server
import json
import socket
import threading
from pathlib import Path

from datacraft import __version__
from datacraft.desktop.shell import (
    SingleInstanceLock,
    pick_port,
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
