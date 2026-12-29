"""Environment-driven server settings for DataCraft."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from datacraft.paths import DataCraftPaths, ensure_dirs, get_paths

ENV_SECRET_KEY = "DATACRAFT_SECRET_KEY"
ENV_MAX_UPLOAD_MB = "DATACRAFT_MAX_UPLOAD_MB"
ENV_PORT = "DATACRAFT_PORT"
ENV_IDLE_MINUTES = "DATACRAFT_IDLE_MINUTES"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_MAX_UPLOAD_MB = 200
DEFAULT_IDLE_MINUTES = 30
_SECRET_FILE_NAME = "secret.key"


@dataclass(frozen=True)
class Settings:
    """Resolved runtime configuration for the FastAPI server."""

    paths: DataCraftPaths
    secret_key: str
    max_upload_mb: int
    idle_minutes: int = DEFAULT_IDLE_MINUTES
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT

    @property
    def max_upload_bytes(self) -> int:
        """Maximum allowed dataset upload size in bytes."""
        return self.max_upload_mb * 1024 * 1024


def _load_or_create_secret(paths: DataCraftPaths) -> str:
    env_secret = os.environ.get(ENV_SECRET_KEY, "").strip()
    if env_secret:
        return env_secret

    secret_path: Path = paths.root / _SECRET_FILE_NAME
    if secret_path.exists():
        stored = secret_path.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    generated = secrets.token_urlsafe(48)
    secret_path.write_text(generated, encoding="utf-8")
    return generated


def load_settings() -> Settings:
    """Load server settings from environment variables and persisted local state."""
    paths = ensure_dirs(get_paths())
    secret_key = _load_or_create_secret(paths)

    raw_max_mb = os.environ.get(ENV_MAX_UPLOAD_MB, str(DEFAULT_MAX_UPLOAD_MB)).strip()
    try:
        max_upload_mb = max(1, int(raw_max_mb))
    except ValueError:
        max_upload_mb = DEFAULT_MAX_UPLOAD_MB

    raw_port = os.environ.get(ENV_PORT, str(DEFAULT_PORT)).strip()
    try:
        port = int(raw_port)
    except ValueError:
        port = DEFAULT_PORT

    raw_idle = os.environ.get(ENV_IDLE_MINUTES, str(DEFAULT_IDLE_MINUTES)).strip()
    try:
        idle_minutes = max(1, int(raw_idle))
    except ValueError:
        idle_minutes = DEFAULT_IDLE_MINUTES

    return Settings(
        paths=paths,
        secret_key=secret_key,
        max_upload_mb=max_upload_mb,
        idle_minutes=idle_minutes,
        host=DEFAULT_HOST,
        port=port,
    )
