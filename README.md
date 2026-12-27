# DataCraft — by Mission-Zero

Desktop-installable offline Windows application for AI lab tabular data preprocessing:
upload datasets, configure a 9-step leakage-safe preprocessing wizard, run pipelines,
and export ML-ready splits.

> **Status**: Phase 0 — project foundations scaffold only (no engine algorithms, API
> routes beyond `/api/health`, UI, or packaging yet).

## Architecture

- `src/datacraft/engine/` — pure Python preprocessing engine (owns `PipelineConfig`)
- `src/datacraft/server/` — FastAPI localhost API + SQLite (WAL) persistence
- `src/datacraft/desktop/` — pywebview desktop shell (Phase 4)
- `web/` — offline no-build-step web UI (Phase 3)
- `packaging/` — PyInstaller / Inno Setup definitions (Phase 4)

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Run checks:

```powershell
ruff check .
pytest -q
```

Run the dev server:

```powershell
python scripts/dev.py
```

## Notes

- All config and API field names use `snake_case`.
- No CDN references anywhere — everything must run offline.
- Architectural decisions are recorded in `docs/decisions.md`.
- Dependency lockfile: `requirements.lock` (generated via `pip freeze --exclude-editable`; `uv` was not available).
