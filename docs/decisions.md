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

## Phase 1 Intentional Behavior Changes vs Legacy

Where `legacy/process.py` contained leakage, silent failures, or inconsistent behavior,
the Phase 1 engine intentionally applies these 11 fixes:

1. **Train-fit log transform (`scaling.py`, `target.py`)**: Computes one shift
   `max(0.0, 1.0 - train_min)` strictly on the training split and applies natural
   `log(x + shift)` to both splits, clipping test values below `train_min` up to
   `train_min` with a warning (legacy computed `min()` separately on test).
2. **Winsorize both splits with train limits (`outliers.py`)**: Fits 5th/95th
   percentile bounds strictly on `X_train` and clips both `X_train` and `X_test`
   (legacy clipped train only).
3. **Z-score constant/NaN guards (`outliers.py`)**: Skips all-NaN and constant
   (`std == 0` / `nunique <= 1`) columns with a warning, preserves NaN rows instead
   of dropping them, and skips any column that would remove all rows (legacy dropped
   all rows on constant or NaN-containing columns).
4. **Explicit `<MISSING>` sentinel (`encoding.py`, `target.py`)**: Replaces NaN with
   `"<MISSING>"` before casting to `str` for label encoding so missing values are
   never silently stringified as `"nan"`; unseen test categories still map to `-1`
   with a warning.
5. **Stratification policy (`pipeline.py`)**: Applies `stratify=y` only when
   `config.stratify` is enabled, the task is classification, `y` has no NaNs, every
   class has >= 2 rows, and both splits can hold all classes; regression + `stratify`
   emits a warning and proceeds unstratified (legacy never passed `stratify=`).
6. **Task detection (`task.py`)**: Non-numeric or boolean targets are classification;
   numeric targets are classification only when all non-null values are finite and
   integer-valued AND `nunique() <= 20`, otherwise regression (replaces legacy
   `nunique() <= 20` alone).
7. **PSO/RFE `fillna(0)` scoring (`selection/pso.py`, `selection/rfe.py`)**: Scores on
   an internal `X.fillna(0)` copy with a single warning when NaNs are present rather
   than silently returning `-1.0`.
8. **Post-encoding `target_count` auto-clamp (`selection/__init__.py`)**: Clamps
   `feature_selection.target_count` to the actual post-encoding feature count with a
   warning (fixes the legacy UI/backend mismatch).
9. **Final ML-readiness gate (`pipeline.py`)**: Fails with an actionable `ValueError`
   listing offending columns if any `NaN` or `inf` remains in `X_train`, `X_test`,
   `y_train`, or `y_test`.
10. **Legacy `.xls` rejection (`io.py`)**: Raises
    `ValueError("Legacy .xls is not supported; convert to .xlsx")`; v1 supports `csv`,
    `json`, `xlsx`, `txt`, and `parquet`.
11. **Reproducible `separated.zip` + `manifest.json` (`pipeline.py`, `manifest.py`)**:
    Writes fixed `ZipInfo` timestamps `(1980, 1, 1, 0, 0, 0)` with `ZIP_DEFLATED` and
    records a sorted-key `manifest.json` containing versions, input SHA-256, canonical
    config, task, stratification flag, row counts, selected features, log shifts,
    winsor limits, target metadata, all warnings (config + runtime), UTC timestamp,
    and duration.
12. **IQR NaN policy aligned with Z-score & PSO oversubscription fix**:
    `apply_iqr` keeps NaN rows (`x[col].isna() | bounds`) consistently with
    `apply_zscore`, and `fitness_score` runs `cross_val_score(..., n_jobs=1)` since
    the inner `RandomForest` already uses `n_jobs=-1`.

## Phase 2 Server & Security Decisions

1. **In-process single-worker job queue (`server/jobs.py`)**: A single daemon thread
   draining `queue.Queue` executes pipeline and profiling jobs sequentially without
   holding SQLite transactions across engine work (avoiding lock contention and
   external broker complexity for a desktop app). `create_app(worker_mode="inline")`
   runs jobs synchronously for deterministic tests. Startup recovery marks stuck
   `queued`/`running` jobs and runs as `failed` (`"Interrupted by app restart"`).
2. **Signed session cookies + server-side `session_id` rotation**: `datacraft_session`
   uses `itsdangerous.URLSafeTimedSerializer` (7-day `max_age`, `HttpOnly`,
   `SameSite=Lax`). Every login and password change writes a fresh UUID `session_id`
   to `users.session_id`; logout clears it. Auth requires cookie `sid == DB sid`,
   so revocation and rotation take effect immediately.
3. **CSRF double-submit protection**: Middleware sets `datacraft_csrf` (non-HttpOnly,
   `SameSite=Lax`) when absent and enforces a matching `X-CSRF-Token` header on all
   `POST`/`PUT`/`PATCH`/`DELETE` requests except `/api/health`.
4. **CSP-sandboxed profiling reports**: `GET /api/reports/{id}` serves HTML with
   `Content-Security-Policy: sandbox allow-scripts allow-popups` (intentionally
   omitting `allow-same-origin` so interactive report JS cannot access our origin or
   cookies) and `X-Content-Type-Options: nosniff`.
5. **`setuptools>=69,<81` pin**: `ydata-profiling` 4.x imports `pkg_resources`, which
   is absent in clean Python 3.12 virtualenvs without `setuptools` and was removed in
   `setuptools>=82`.
6. **Future profiling migration candidate**: `ydata-profiling` emits a deprecation
   warning recommending `fg-data-profiling`; evaluating `fg-data-profiling` is
   deferred to a future maintenance cycle so v1 dependencies stay frozen.

## Phase 3 UI & Educational Layer Decisions

1. **No-build-step vanilla ES modules + hand-written CSS**: Zero Node.js/bundler
   toolchain, zero CDN links, and system font stack keep the app completely offline
   and trivial to bundle inside PyInstaller in Phase 4.
2. **Hash-based client routing (`#/...`)**: Eliminates SPA fallback routing complexity
   on FastAPI and pairs cleanly with `pywebview` local URLs. A central cleanup hook
   cancels active job-polling timers on every route change.
3. **Strict offline CSP on app HTML**: `HTMLCSPMiddleware` enforces
   `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'`
   without overwriting the stricter sandbox CSP on `/api/reports/{id}`.
4. **Bundled synthetic teaching datasets (`src/datacraft/demo_data/`)**: Three
   synthetic CSVs (`student_performance.csv`, `house_prices.csv`, `telecom_churn.csv`)
   are packaged offline and copied per user on import so students can practice every
   wizard step immediately without external downloads.
5. **Educational layer (v1)**: Every wizard step includes a collapsible "Why this
   matters" card, Run Details pairs engine warning strings with plain-language
   explanations, `#/learn` hosts 9 concise articles + glossary, and demo datasets are
   explicitly labeled "Teaching dataset".

## Phase 4 Desktop Shell & Packaging Decisions

1. **pywebview (Edge WebView2) + localhost FastAPI**: Native lightweight Windows
   window without shipping a 150+ MB Electron/Chromium runtime; uses Windows' built-in
   Evergreen WebView2 (with optional silent offline redistributable fallback in Inno).
2. **One-folder PyInstaller (`COLLECT`)**: Much faster startup and cleaner antivirus
   behavior than `--onefile` (no temp-dir re-extraction of numpy/scipy/pyarrow on
   every launch).
3. **Per-user Inno Setup (`PrivilegesRequired=lowest`)**: Installs into
   `{localappdata}\Programs\DataCraft` with no admin rights required, matching AI lab
   PCs. User data stays in `%LOCALAPPDATA%\DataCraft` and is preserved on uninstall
   by default.
4. **`JOBLIB_MULTIPROCESSING=0` + `multiprocessing.freeze_support()`**: In frozen
   PyInstaller builds, `scikit-learn`'s `n_jobs=-1` uses `joblib`/`loky` which
   respawns `sys.executable` (relaunching the GUI app!). Forcing threading mode
   prevents fork-bombs while RandomForest C code still releases the GIL.
5. **Persistent WebView2 storage (`storage_path=<data root>/webview`)**: Runs with
   `private_mode=False` so signed session cookies and `localStorage` theme/wizard
   drafts survive app restarts.
6. **Frozen-safe resource helper (`src/datacraft/resources.py`)**: Resolves `web/`,
   `branding/`, `schema.sql`, and `demo_data/` via `sys._MEIPASS` when frozen and
   repository root in dev mode.

## Phase 4.1 Hotfix Decisions

1. **Dynamic `ydata_profiling` imports in PyInstaller**: `ydata_profiling/model/pandas/__init__.py`
   loads 18 `describe_*` modules via `importlib.import_module()`, which static analysis
   misses. `packaging/datacraft.spec` now uses `collect_submodules` for
   `ydata_profiling`, `visions`, and `multimethod`, and the frozen smoke test asserts
   both raw and clean profiling complete inside `DataCraft.exe`.
   Additionally, `typeguard`'s `@typechecked` calls `inspect.getsource()`, which raises
   `OSError: could not get source code` on frozen bytecode (`ydata_profiling.visualisation.plot`);
   `packaging/entry.py` guards `typeguard._decorators.instrument` to fall back cleanly
   without crashing when source is unavailable. Finally, `matplotlib.backends.backend_svg`
   and `backend_agg` are added to `hiddenimports` so `ydata_profiling` can render SVG/PNG plots.
2. **Desktop-native downloads via `js_api` + `ALLOW_DOWNLOADS`**: WebView2 blocks
   standard anchor downloads by default. `shell.py` enables `ALLOW_DOWNLOADS` and
   exposes `DesktopApi.save_file` / `pick_folder`; the UI uses one unified
   `downloadArtifact` / `saveReportHtml` helper honoring user save-location settings.
3. **In-app sandboxed report viewer (`#/reports/{id}`)**: Replaces `window.open`
   with an in-app route embedding `/api/reports/{id}` inside a full-height `<iframe>`
   protected by the server's `sandbox allow-scripts allow-popups` CSP header.

## Phase 4.2 Upgrade Integrity Diagnosis & Fixes (v0.1.2)

- **Diagnosis (`0.1.0` → `0.1.1` in-place upgrade showed old frontend)**:
  - Checked HKCU uninstall key (`InstallLocation=D:\DataCraft\`, `DisplayVersion=0.1.1`).
  - SHA-256 comparison of `D:\DataCraft\_internal\web\...` vs `dist\DataCraft\_internal\web\...`
    showed **100% match** on all 5 checked files (`index.html`: `69A32A52E30A`,
    `main.js`: `36EEFBA64B4E`, `wizard.js`: `B388C6A87423`, `datasets.js`: `9835D52B3539`,
    `run_detail.js`: `3AE13D7E734B`), confirming `installer.iss`'s `ignoreversion` flag had
    already overwritten disk files correctly.
  - Response header inspection showed **`Cache-Control: None`** on `/`, `/assets/css/*`,
    and `/assets/js/*`. Consequently, WebView2's persistent HTTP cache under
    `%LOCALAPPDATA%\DataCraft\webview\EBWebView` served stale heuristic-cached `0.1.0`
    HTML/JS/CSS assets.
- **Fixes**:
  1. `packaging/installer.iss`: All `[Files]` entries explicitly include `ignoreversion`
     (protected by unit test).
  2. `server/app.py`: HTML responses emit `Cache-Control: no-store`; `/assets/*` emits
     `Cache-Control: no-cache` with ETag revalidation (`304` supported on JS modules).
  3. Serve-time cache busting: `GET /` appends `?v={__version__}` to every CSS/JS asset
     reference, and `/assets/js/{path}` appends `?v={__version__}` to relative ES module
     imports so already-cached heuristic sub-module entries are bypassed automatically on
     the first launch after any version bump.

## Phase 4.3 WebView2 Stale-Cache Purge & Self-Heal (v0.1.3)

- **Why headers alone weren't enough**: WebView2 already held a heuristically cached
  entry for `/` from `0.1.0` (served with no cache headers). It returned that stale
  HTML without revalidating, so new server headers and `?v=` rewriting on `index.html`
  were never even requested. Server headers cannot retroactively invalidate an
  already-cached entry.
- **Shell-side & self-healing fixes**:
  1. Entry-point URL includes `?v={__version__}` (`http://127.0.0.1:{port}/?v=0.1.3`),
     giving every release a fresh top-level HTML cache key.
  2. Before `webview.start()`, `purge_webview_cache_on_version_change` compares
     `<data root>/webview_version.txt` against `__version__` and recursively deletes
     ONLY `Cache`, `Code Cache`, and `GPUCache` directories under
     `webview/EBWebView` — leaving `Network/Cookies`, `Local Storage`,
     `Session Storage`, and `Preferences` untouched.
  3. Belt-and-braces HTML headers: `Cache-Control: no-store`, `Pragma: no-cache`,
     `Expires: 0`.
  4. CSP-safe self-heal beacon: dynamic `GET /assets/js/version.js` exports
     `UI_VERSION`. `main.js` compares it to `/api/health` and triggers one guarded
     `location.replace('/?v=<ver>&cb=<ts>')` on mismatch (no inline scripts).
  5. Settings → About shows both **App version** and **UI version** with a warning
     chip if they ever diverge.
- **Testing blind spot recorded**: The frozen HTTP smoke test exercises the real
  `DataCraft.exe` server, profiling, and downloads, but cannot drive the embedded
  WebView2 browser cache. The visible App/UI version readout in Settings → About
  compensates by making any future stale-asset mismatch immediately diagnosable.
