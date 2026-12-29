"""pywebview desktop shell wrapping the local DataCraft FastAPI server."""

from __future__ import annotations

import base64
import ctypes
import faulthandler
import json
import logging
import multiprocessing
import os
import shutil
import socket
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from datacraft import __version__
from datacraft.paths import ensure_dirs

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MUTEX_NAME = "Local\\DataCraft-SingleInstance"
_ERROR_ALREADY_EXISTS = 183
_CACHE_DIR_NAMES = frozenset({"Cache", "Code Cache", "GPUCache"})
_WEBVIEW_VERSION_FILE = "webview_version.txt"


def build_app_url(
    port: int,
    version: str = __version__,
    host: str = DEFAULT_HOST,
) -> str:
    """Build the top-level desktop window URL with a version cache-busting parameter."""
    return f"http://{host}:{int(port)}/?v={version}"


def purge_webview_cache_on_version_change(
    data_root: Path,
    current_version: str = __version__,
    logger: logging.Logger | None = None,
) -> list[Path]:
    """Delete ONLY WebView2 HTTP/code/GPU cache dirs when the app version changes.

    Leaves ``Network/Cookies``, ``Local Storage``, ``Session Storage``, and
    ``Preferences`` untouched so accounts, theme, drafts, and download settings
    survive upgrades. Tolerates locked files and never aborts startup.
    """
    log = logger or logging.getLogger("datacraft.desktop")
    marker = data_root / _WEBVIEW_VERSION_FILE
    last_version = marker.read_text(encoding="utf-8").strip() if marker.is_file() else None
    if last_version == current_version:
        return []

    purged: list[Path] = []
    eb_root = data_root / "webview" / "EBWebView"
    if eb_root.is_dir():
        for dirpath, dirnames, _filenames in os.walk(eb_root):
            matches = [d for d in dirnames if d in _CACHE_DIR_NAMES]
            for name in matches:
                target = Path(dirpath) / name
                try:
                    shutil.rmtree(target)
                    purged.append(target)
                    log.info("Purged stale WebView2 cache directory: %s", target)
                except OSError as exc:
                    log.warning("Could not purge WebView2 cache directory %s: %s", target, exc)
                # Do not descend into a matched cache directory.
                dirnames.remove(name)

    data_root.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{current_version}\n", encoding="utf-8")
    log.info(
        "WebView2 version marker updated %s -> %s (purged %d cache dir(s))",
        last_version,
        current_version,
        len(purged),
    )
    return purged


class SingleInstanceLock:
    """Windows named mutex preventing multiple concurrent DataCraft instances."""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self.name = name
        self._handle: int | None = None
        self.already_running = False

    def acquire(self) -> bool:
        """Acquire the mutex; returns ``False`` if another instance already holds it."""
        if sys.platform != "win32":
            return True
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, self.name)
        last_error = int(kernel32.GetLastError())
        self._handle = int(handle) if handle else None
        if last_error == _ERROR_ALREADY_EXISTS:
            self.already_running = True
            return False
        return bool(self._handle)

    def release(self) -> None:
        """Release the acquired mutex handle, if any."""
        if sys.platform == "win32" and self._handle:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self._handle))  # type: ignore[attr-defined]
            self._handle = None


def focus_existing_window(title: str = "DataCraft") -> bool:
    """Best-effort focus of an already-running DataCraft window on Windows."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    hwnd = user32.FindWindowW(None, title)
    if hwnd:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    return False


def pick_port(host: str = DEFAULT_HOST, preferred: int = DEFAULT_PORT) -> int:
    """Return ``preferred`` if available, otherwise ask the OS for a free port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, preferred))
            return preferred
        except OSError:
            sock.bind((host, 0))
            return int(sock.getsockname()[1])


def write_runtime_json(
    data_root: Path,
    *,
    port: int,
    pid: int,
    version: str = __version__,
) -> Path:
    """Atomically write ``runtime.json`` inside ``data_root``."""
    data_root.mkdir(parents=True, exist_ok=True)
    target = data_root / "runtime.json"
    tmp = data_root / "runtime.json.tmp"
    payload = {"port": int(port), "pid": int(pid), "version": str(version)}
    tmp.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    return target


def wait_for_health(
    url: str,
    *,
    timeout: float = 60.0,
    interval: float = 0.25,
) -> bool:
    """Poll ``url`` until HTTP 200 is returned or ``timeout`` seconds elapse."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:  # noqa: S310
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(interval)
    return False


def _show_crash_dialog(log_path: Path, message: str) -> None:
    text = (
        f"DataCraft encountered an unexpected error and must close.\n\n"
        f"{message}\n\nCrash log saved to:\n{log_path}"
    )
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, text, "DataCraft — Error", 0x10)  # type: ignore[attr-defined]
    else:
        sys.stderr.write(text + "\n")


def _write_crash_log(logs_dir: Path, exc: BaseException) -> Path:
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    crash_path = logs_dir / f"crash-{stamp}.log"
    crash_path.write_text("".join(traceback.format_exception(exc)), encoding="utf-8")
    return crash_path


def _ensure_std_streams() -> None:
    """Avoid crashes in console=False frozen builds where sys.stdout/stderr are None."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


class DesktopApi:
    """JavaScript bridge exposed to the pywebview shell for native file saving."""

    def __init__(self) -> None:
        self._window: Any = None

    def attach_window(self, window: Any) -> None:
        """Bind the created pywebview window instance for native dialogs."""
        self._window = window

    def _dialog_type(self, name: str) -> Any:
        import webview

        file_dialog_enum = getattr(webview, "FileDialog", None)
        if file_dialog_enum is not None:
            return getattr(file_dialog_enum, name)
        return getattr(webview, f"{name}_DIALOG")

    def save_file(
        self,
        suggested_name: str,
        data_b64: str,
        directory: str | None = None,
    ) -> dict[str, Any]:
        """Decode base64 bytes and save directly to ``directory`` or via native SAVE dialog."""
        safe_name = Path(suggested_name or "download").name.strip() or "download"
        raw_bytes = base64.b64decode(data_b64)

        if directory and str(directory).strip():
            target_dir = Path(str(directory)).expanduser()
            target_dir.mkdir(parents=True, exist_ok=True)
            target_path = target_dir / safe_name
            target_path.write_bytes(raw_bytes)
            return {"saved": True, "path": str(target_path)}

        if self._window is None:
            raise RuntimeError("Desktop window is not attached")

        result = self._window.create_file_dialog(
            self._dialog_type("SAVE"),
            save_filename=safe_name,
        )
        if not result:
            return {"saved": False, "path": None}

        chosen = result[0] if isinstance(result, (list, tuple)) else result
        if not chosen:
            return {"saved": False, "path": None}

        chosen_path = Path(str(chosen))
        chosen_path.parent.mkdir(parents=True, exist_ok=True)
        chosen_path.write_bytes(raw_bytes)
        return {"saved": True, "path": str(chosen_path)}

    def pick_folder(self) -> str | None:
        """Open a native folder-picker dialog and return the chosen path or ``None``."""
        if self._window is None:
            return None
        result = self._window.create_file_dialog(self._dialog_type("FOLDER"))
        if not result:
            return None
        chosen = result[0] if isinstance(result, (list, tuple)) else result
        return str(chosen) if chosen else None


def main() -> int:
    """Launch the DataCraft desktop shell and embedded localhost server."""
    # Must be set before sklearn/joblib imports so frozen builds never respawn the EXE.
    os.environ["JOBLIB_MULTIPROCESSING"] = "0"
    multiprocessing.freeze_support()
    _ensure_std_streams()

    paths = ensure_dirs()
    lock = SingleInstanceLock()
    if not lock.acquire():
        focus_existing_window("DataCraft")
        lock.release()
        return 0

    fault_file = (paths.logs / "faulthandler.log").open("a", encoding="utf-8")
    faulthandler.enable(file=fault_file)

    runtime_path: Path | None = None
    server = None
    server_thread: threading.Thread | None = None
    try:
        import uvicorn
        import webview

        from datacraft.server.app import create_app

        preferred_port = int(os.environ.get("DATACRAFT_PORT", str(DEFAULT_PORT)))
        port = pick_port(DEFAULT_HOST, preferred_port)
        app = create_app(worker_mode="threaded")
        config = uvicorn.Config(
            app=app,
            host=DEFAULT_HOST,
            port=port,
            log_config=None,
            access_log=False,
        )
        server = uvicorn.Server(config)

        server_thread = threading.Thread(
            target=server.run,
            name="datacraft-uvicorn",
            daemon=True,
        )
        server_thread.start()

        health_url = f"http://{DEFAULT_HOST}:{port}/api/health"
        if not wait_for_health(health_url, timeout=60.0):
            raise RuntimeError("Local DataCraft server failed to become healthy within 60s")

        runtime_path = write_runtime_json(
            paths.root,
            port=port,
            pid=os.getpid(),
            version=__version__,
        )

        storage_dir = paths.root / "webview"
        storage_dir.mkdir(parents=True, exist_ok=True)
        purge_webview_cache_on_version_change(
            paths.root,
            current_version=__version__,
            logger=logging.getLogger("datacraft.server"),
        )
        app_url = build_app_url(port, version=__version__, host=DEFAULT_HOST)

        webview.settings["ALLOW_DOWNLOADS"] = True
        api_bridge = DesktopApi()
        window = webview.create_window(
            "DataCraft",
            app_url,
            width=1280,
            height=860,
            min_size=(1000, 680),
            js_api=api_bridge,
        )
        api_bridge.attach_window(window)
        webview.start(private_mode=False, storage_path=str(storage_dir))
        return 0
    except KeyboardInterrupt:
        return 0
    except BaseException as exc:
        if isinstance(exc, SystemExit):
            raise
        crash_path = _write_crash_log(paths.logs, exc)
        _show_crash_dialog(crash_path, str(exc))
        return 1
    finally:
        if server is not None:
            server.should_exit = True
        if server_thread is not None:
            server_thread.join(timeout=5.0)
        if runtime_path is not None:
            runtime_path.unlink(missing_ok=True)
        try:
            faulthandler.disable()
            fault_file.close()
        except OSError:
            pass
        lock.release()
