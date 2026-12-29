# Changelog

All notable changes to **DataCraft** (by Mission-Zero) are documented here.

## [1.0.0] — 2026-12-29

First production release of the offline Windows desktop rebuild (replacing the
legacy PHP/MySQL course project).

### Added
- **Hardening & Shared-Lab Safety**:
  - Transparent `argon2id` hash upgrade on login via `check_needs_rehash`.
  - Idle auto-logout (default 30 min, configurable via `DATACRAFT_IDLE_MINUTES`) with
    60-second warning toast; paused automatically during active job polling.
  - Global **"Server unreachable"** banner with Retry button in the web UI.
  - `.gitattributes` (`* text=auto` + explicit binary rules).
- **CI/CD & Documentation**:
  - `.github/workflows/ci.yml` (`windows-latest`, Python 3.12, `ruff`, `pytest`).
  - `.github/workflows/release.yml` (tag `v*`, tests gate, PyInstaller bundle, cached
    WebView2 redist, Inno Setup installer, GitHub Release via `GITHUB_TOKEN`).
  - Full `README.md`, `docs/student-guide.md`, `docs/release.md` (covering public and
    private repo distribution), `LICENSE` (MIT), and `CHANGELOG.md`.

### Fixed
- **Human-readable config review everywhere**: Both Wizard Review and Run Detail now
  display grouped cards for all 9 pipeline steps; raw JSON lives exclusively inside
  a collapsed `<details>Raw JSON (advanced)</details>` disclosure.

---

## [0.1.3] — 2026-12-29 (Phase 4.3)
- Entry-point URL cache busting (`/?v=<version>`) in the pywebview shell.
- Selective WebView2 HTTP cache purge (`Cache`, `Code Cache`, `GPUCache` only) on
  version change while preserving cookies, localStorage, and user state.
- Belt-and-braces HTML headers (`Cache-Control: no-store`, `Pragma: no-cache`,
  `Expires: 0`) and dynamic `GET /assets/js/version.js` self-heal beacon.
- Settings → About displays both **App version** and **UI version** with mismatch warning.

## [0.1.2] — 2026-12-29 (Phase 4.2)
- Diagnosed in-place upgrade stale UI root cause (missing `Cache-Control` headers
  caused WebView2 to serve heuristic-cached `0.1.0` assets despite matching disk hashes).
- Added `Cache-Control: no-cache` + ETag/`304` on `/assets/*`, `ignoreversion` on
  all `[Files]` entries, and serve-time `?v=<version>` rewriting on HTML and ES imports.

## [0.1.1] — 2026-12-29 (Phase 4.1)
- Fixed three stacked frozen profiling issues in PyInstaller: dynamic
  `ydata_profiling.model.pandas.*` imports (`collect_submodules`), `typeguard`
  `inspect.getsource` crash on bytecode (`packaging/entry.py` guard), and missing
  `matplotlib.backends.backend_svg` / `backend_agg` backends.
- Enabled WebView2 `ALLOW_DOWNLOADS` + native `DesktopApi` (`save_file`, `pick_folder`)
  and Settings → Downloads (ask toggle + default folder).
- Added in-app sandboxed `#/reports/{id}` viewer replacing `window.open`.
- Added readable wizard review cards, two-way split numeric input, and upload/demo
  import success banner with row highlight.
- Extended frozen smoke test to verify raw/clean profiling, reports, and downloads.

## [0.1.0] — 2026-12-27 (Phases 0–4)
- **Phase 0**: Python 3.12 src-layout, frozen `PipelineConfig` contract, SQLite WAL
  schema, `platformdirs` paths, legacy audit docs imported.
- **Phase 1**: Leakage-safe 9-step engine with 11 intentional correctness fixes vs
  legacy (`train-fit` log shift, winsor both splits, Z-score & IQR NaN/constant guards,
  `<MISSING>` sentinel, stratification policy, improved task detection, `fillna(0)`
  selection scoring, post-encoding `target_count` auto-clamp, ML-readiness gate,
  `.xls` rejection, deterministic ZIP & `manifest.json`).
- **Phase 2**: Localhost FastAPI server (`argon2id` auth, signed sessions + `sid`
  rotation, CSRF double-submit, ownership-scoped `404` isolation, atomic single-worker
  job queue, startup recovery, CSP-sandboxed report serving).
- **Phase 3**: Offline no-build-step UI (Velzon-inspired navy sidebar + light/dark
  content themes), 9-step wizard, educational layer, 3 synthetic teaching CSVs.
- **Phase 4**: `pywebview` shell (named mutex, `JOBLIB_MULTIPROCESSING=0`,
  `faulthandler`, crash dialog, persistent storage), PyInstaller one-folder bundle,
  per-user Inno Setup 6 installer with bundled WebView2 Evergreen Standalone x64.
