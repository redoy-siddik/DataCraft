# DataCraft Architectural Decisions

These decisions are locked for v1 and should not be revisited without an explicit ADR.

1. **Database — SQLite with WAL mode**: Single-file local database (`datacraft.db`)
   configured with `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`.
2. **Accounts — username + password only**: No email, no phone number. Password hashing
   will use Argon2 (`argon2-cffi`).
3. **Supported tabular formats (v1)**: `csv`, `json`, `xlsx`, `txt`, `parquet`.
   Legacy `.xls` support is intentionally dropped.
4. **Dependency direction — engine owns the contract**: `datacraft.engine.config`
   defines `PipelineConfig`. `datacraft.server` imports `datacraft.engine`; the engine
   must never import from `datacraft.server`.
5. **Naming convention — `snake_case` everywhere**: All config fields, JSON payloads,
   and API contracts use `snake_case` (eliminating legacy `camelCase` drift).
6. **Offline-first — zero CDN references**: All UI assets, libraries, and tooling must
   work completely offline in an AI lab desktop environment.
7. **Python layout**: Python 3.12, `src/` layout, package name `datacraft`, full type
   hints, `ruff`-clean, `pytest` green.
8. **Outlier execution order**: Overlapping columns are allowed across `outlier_iqr`,
   `outlier_zscore`, and `outlier_winsor`. When a column appears in more than one list,
   the engine applies them in deterministic order: IQR -> Z-score -> Winsorize.
9. **Feature selection `target_count` upper bound**: Validated engine-side post-encoding
   (auto-clamped to the available encoded feature count with a manifest warning), fixing
   the legacy UI/backend mismatch.
10. **Dependency lockfile**: `uv` was not installed in the Phase 0 environment, so
    dependencies are locked in `requirements.lock` via `pip freeze --exclude-editable`
    (tracked in git).
