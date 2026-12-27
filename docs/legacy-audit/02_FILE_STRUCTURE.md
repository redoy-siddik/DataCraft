# DataCraft — File Structure

> Complete directory tree of the repository excluding `.git/` and `.venv/` internals. Runtime storage directories under `storage/` are collapsed (verified empty at snapshot time). Total application source/config files: **38** (5,045 total lines including blanks/comments).

## Annotated Directory Tree

```text
Mission-Zero-DB-main/
├── app/
│   ├── config/
│   │   ├── config.php                        # 20 LOC  | Session bootstrap, path constants, PYTHON_BIN, PLATFORM_GUIDE_URL, timezone
│   │   └── db.php                            # 26 LOC  | PDO MySQL singleton factory getDb() reading DB_* env vars
│   └── lib/
│       ├── auth.php                          # 32 LOC  | currentUser(), loginUser() (bcrypt verification)
│       ├── helpers.php                       # 177 LOC | jsonResponse, auth gates, ensureDirectories, runPythonScript, parsePythonJsonLine, validators
│       ├── history.php                       # 99 LOC  | summarizePipelineConfig() for dashboard history badges
│       └── nav.php                           # 46 LOC  | pipelineCompletedForUser(), renderAppNav()
├── database/
│   ├── schema.sql                            # 129 LOC | DDL: 5 tables, 3 triggers, 2 procedures, 1 view
│   ├── seed.sql                              # 111 LOC | 20 sample users/datasets/runs/profiles/audit_logs (placeholder hashes)
│   ├── queries.sql                           # 72 LOC  | Standalone SQL demo/verification queries
│   └── migrations/
│       └── 001_profile_and_updates.sql       # 17 LOC  | Drops & recreates sp_update_user_profile (3 params, drops email)
├── public/
│   ├── api/
│   │   ├── auth.php                          # 45 LOC  | POST ?action=login | ?action=register
│   │   ├── dataset_info.php                  # 32 LOC  | Calls process.py dataset_info for session last_dataset_id
│   │   ├── history.php                       # 62 LOC  | GET paginated pipeline_runs joined with datasets
│   │   ├── pipeline_status.php               # 23 LOC  | Checks status of session last_run_id
│   │   ├── process_pipeline.php              # 135 LOC | Builds config JSON, writes file + DB tx, runs process.py run_pipeline
│   │   ├── profile.php                       # 87 LOC  | GET / POST / DELETE current user profile
│   │   ├── profile_clean.php                 # 46 LOC  | Calls process.py profile_clean_splits, inserts profiles row
│   │   ├── profile_raw.php                   # 35 LOC  | Calls process.py profile_raw for POST dataset_id, inserts profiles row
│   │   └── upload.php                        # 47 LOC  | POST multipart dataset upload to storage/uploads/raw/
│   ├── assets/
│   │   ├── css/
│   │   │   └── style.css                     # 859 LOC | Full UI theme, CSS-injected "Data Craft" header, wizard/history styles
│   │   └── js/
│   │       ├── auth.js                       # 68 LOC  | Login, register, profile update, delete profile handlers
│   │       ├── clean.js                      # 51 LOC  | Download triggers and clean profiling popup tab handler
│   │       ├── history.js                    # 73 LOC  | Paginated dashboard history table fetcher & renderer
│   │       ├── pipeline.js                   # 804 LOC | 9-step wizard state, dynamic limits, FormData builder, submit handler
│   │       └── upload.js                     # 159 LOC | Drag-and-drop upload, raw profiling popup tab handler
│   ├── clean-data.php                        # 36 LOC  | Clean data export & profiling page (gated on completed run)
│   ├── dashboard.php                         # 55 LOC  | Home dashboard, platform guide link, pipeline history table
│   ├── download.php                          # 47 LOC  | Streams combined.csv or separated.zip for session last_run_id
│   ├── index.php                             # 46 LOC  | Login & registration page
│   ├── logout.php                            # 5 LOC   | Destroys session & redirects to index.php
│   ├── profile.php                           # 63 LOC  | Account info display, update form, delete button
│   ├── raw-data.php                          # 41 LOC  | Upload drop-zone & raw profiling trigger page
│   ├── report.php                            # 19 LOC  | Serves HTML report from storage/reports/ by basename(?f=)
│   └── set-parameters.php                    # 139 LOC | 9-step pipeline wizard HTML shell
├── python/
│   ├── process.py                            # 575 LOC | CLI engine: dataset_info, profiling, 9-stage pipeline, PSO, RFE
│   └── requirements.txt                      # 8 LOC   | Pinned version ranges for 7 Python packages
├── storage/                                  # [Runtime — gitignored except parent dir; empty at snapshot]
│   ├── configs/                              # Expected: pipeline_{datasetId}_{ts}.json
│   ├── reports/                              # Expected: raw_profile_{datasetId}_{ts}.html, clean_profile_{runId}_{ts}.html
│   └── uploads/
│       ├── clean/                            # Expected: run_{datasetId}_{ts}/{X_train,X_test,y_train,y_test,combined}.csv, separated.zip
│       └── raw/                              # Expected: raw_{uniqid}_{sanitized_name}
├── Documents/                                # [Pre-existing empty dir; populated by this documentation set]
├── .idea/                                    # [Extra — gitignored JetBrains IDE metadata, 6 files]
├── .venv/                                    # [Extra — gitignored Python virtualenv directory]
├── .gitignore                                # 86 LOC  | Ignores storage subdirs, .env, Python/PHP artifacts, IDEs, archives
├── bash.exe.stackdump                        # [Extra/Generated — 30 LOC, 1,217 bytes MSYS2 crash dump; NOT in .gitignore]
└── README.md                                 # 670 LOC | Existing project documentation (v2.2)
```

---

## Per-File Responsibility & Key Symbols

### Backend Core (`app/`)

| File | LOC | Responsibility | Key Functions / Constants |
|------|----:|----------------|---------------------------|
| `app/config/config.php` | 20 | Starts PHP session, defines paths, Python path, guide URL, timezone | `APP_ROOT`, `STORAGE_ROOT`, `RAW_UPLOAD_DIR`, `CLEAN_UPLOAD_DIR`, `REPORT_DIR`, `CONFIG_DIR`, `PYTHON_DIR`, `BASE_URL`, `PYTHON_BIN`, `PLATFORM_GUIDE_URL` |
| `app/config/db.php` | 26 | Lazy singleton PDO MySQL connection | `getDb()` |
| `app/lib/auth.php` | 32 | User lookup & password verification | `currentUser()`, `loginUser()` |
| `app/lib/helpers.php` | 177 | Shared HTTP, auth, FS, IPC, validation, DB error helpers | `jsonResponse()`, `requireAuth()`, `apiRequireAuth()`, `sanitizeFileName()`, `allowedExtensions()`, `ensureDirectories()`, `runPythonScript()`, `validateRegistrationFields()`, `validateProfileFields()`, `apiDatabaseErrorMessage()`, `mapDuplicateUserError()`, `parsePythonJsonLine()` |
| `app/lib/history.php` | 99 | Converts `config_json` array into summary string | `summarizePipelineConfig()` |
| `app/lib/nav.php` | 46 | Auth-aware top navigation & clean-data access gate | `pipelineCompletedForUser()`, `renderAppNav()` |

### Database (`database/`)

| File | LOC | Responsibility | Key Objects |
|------|----:|----------------|-------------|
| `database/schema.sql` | 129 | Full schema reset + creation | `users`, `datasets`, `pipeline_runs`, `profiles`, `audit_logs`, `trg_users_phone_format`, `trg_dataset_audit`, `trg_pipeline_status_audit`, `sp_update_user_profile`, `sp_dataset_summary`, `vw_user_dataset_stats` |
| `database/seed.sql` | 111 | Inserts 20 sample rows per table | Placeholder hashes; legacy `config_json` keys |
| `database/queries.sql` | 72 | Sample analytical & demo SQL statements | References `vw_user_dataset_stats`, `sp_update_user_profile` (4-arg legacy call), `sp_dataset_summary` |
| `database/migrations/001_profile_and_updates.sql` | 17 | Updates `sp_update_user_profile` to drop `p_email` | `sp_update_user_profile(p_user_id, p_username, p_phone)` |

### Public Pages, Downloads & API (`public/`)

| File | LOC | Responsibility | Notes |
|------|----:|----------------|-------|
| `public/index.php` | 46 | Login + registration forms | Redirects logged-in users to `dashboard.php` |
| `public/dashboard.php` | 55 | Home dashboard + history table + guide link | Loads `history.js` |
| `public/raw-data.php` | 41 | File upload form + raw profile button | Injects `window.__lastDatasetId`; loads `upload.js` |
| `public/set-parameters.php` | 139 | 9-step wizard HTML shell | Loads `pipeline.js` |
| `public/clean-data.php` | 36 | Downloads + clean profile button | Redirects to `set-parameters.php` if `!pipelineCompletedForUser()` |
| `public/profile.php` | 63 | Profile display, update form, delete button | Loads `auth.js` |
| `public/logout.php` | 5 | Session destroy & redirect | Does not clear cookie or `$_SESSION` array |
| `public/download.php` | 47 | Streams `combined.csv` or `separated.zip` | Uses `$_SESSION['last_run_id']` |
| `public/report.php` | 19 | Streams raw HTML from `storage/reports/` | Uses `basename($_GET['f'])`; no ownership check |
| `public/api/auth.php` | 45 | Login & registration API | `?action=login\|register` |
| `public/api/upload.php` | 47 | Multipart dataset upload | Sets `$_SESSION['last_dataset_id']` |
| `public/api/profile_raw.php` | 35 | Triggers `process.py profile_raw` | Requires `$_POST['dataset_id']` |
| `public/api/dataset_info.php` | 32 | Triggers `process.py dataset_info` | Uses `$_SESSION['last_dataset_id']` |
| `public/api/process_pipeline.php` | 135 | Triggers `process.py run_pipeline` | Local helpers: `decodeJsonList()`, `decodeJsonObject()` |
| `public/api/profile_clean.php` | 46 | Triggers `process.py profile_clean_splits` | Uses `$_SESSION['last_run_id']` |
| `public/api/pipeline_status.php` | 23 | Checks `last_run_id` completion | **Unused by frontend JS** |
| `public/api/history.php` | 62 | Paginated run history JSON | Calls `summarizePipelineConfig()` |
| `public/api/profile.php` | 87 | GET/POST/DELETE user profile | Calls `sp_update_user_profile` |

### Python & Frontend Assets

| File | LOC | Responsibility | Key Exports / Functions |
|------|----:|----------------|-------------------------|
| `python/process.py` | 575 | Tabular engine, EDA profiling, PSO/RFE | See full inventory in [`06_PYTHON_ENGINE.md`](06_PYTHON_ENGINE.md) |
| `python/requirements.txt` | 8 | Python dependency constraints | 7 packages |
| `public/assets/css/style.css` | 859 | Entire app stylesheet | CSS custom properties; `body::before` injects `"Data Craft"` |
| `public/assets/js/auth.js` | 68 | Auth & profile form handlers | `postForm()`, `formatFieldErrors()` |
| `public/assets/js/upload.js` | 159 | Drag-and-drop upload & raw profiling | `getFileExtension()`, `isAllowedFile()`, `setSelectedFile()` |
| `public/assets/js/pipeline.js` | 804 | 9-step wizard engine | `pipelineState`, `usableFeatureCount()`, `updateFeatureSelectionLimits()`, `buildFormPayload()`, `loadDatasetInfo()` |
| `public/assets/js/clean.js` | 51 | Download buttons & clean profiling | Listeners on `#downloadCombinedBtn`, `#downloadSeparatedBtn`, `#cleanVizBtn` |
| `public/assets/js/history.js` | 73 | History pagination & safe HTML render | `loadHistory()`, `escapeHtml()`, `formatDate()` |

---

## Extra, Unexpected, Unused, or Generated Files

| Path | Classification | Details |
|------|----------------|---------|
| `bash.exe.stackdump` | **Unexpected / Generated** | 30-line MSYS2 (`msys-2.0.dll`) crash dump at repo root. Absent from `README.md` and `.gitignore`. |
| `.idea/` (6 files) | **Extra / IDE metadata** | JetBrains project files (`Mission-Zero-DB-main.iml`, `modules.xml`, `misc.xml`, `workspace.xml`, `.gitignore`, `inspectionProfiles/profiles_settings.xml`). Ignored by `.gitignore:69`. Contains machine-specific path references and legacy module name. |
| `.venv/` | **Extra / Local env** | Python virtual environment directory at repo root. Ignored by `.gitignore:23`; referenced by hardcoded `PYTHON_BIN` in `app/config/config.php:17`. |
| `Documents/` | **Extra (pre-existing)** | Empty folder prior to generating this doc set; absent from `README.md`. |
| `public/api/pipeline_status.php` | **Unused endpoint** | Implemented and documented in `README.md`, but no JS module or PHP page calls it. |
| `python/process.py` → `profile_clean` CLI cmd (`L553-557`) | **Dead CLI branch** | Defined in `main()`, never invoked by PHP (superseded by `profile_clean_splits`). |
| `python/process.py` → `apply_pso_feature_selection()` (`L381-382`) | **Legacy wrapper** | Alias forwarding to `apply_feature_selection()`; still called by `run_pipeline()` at `L471`. |
| `python/process.py` → `encoders` dict (`L446,452`) | **Dead local variable** | Stores fitted `LabelEncoder` instances inside `run_pipeline()` but never reads or persists them. |
| `python/process.py` → `LegacyRNG` (`L229-236`) | **Dead fallback (on NumPy ≥ 2)** | `requirements.txt` pins `numpy>=2.0.0`, where `np.random.default_rng` always exists. |
| `database/schema.sql` → `sp_dataset_summary`, `vw_user_dataset_stats` | **Unused by app** | Referenced only in `database/queries.sql`, never called from PHP. |
| `database/schema.sql` → `audit_logs` | **Write-only by app** | Populated by triggers on `datasets` insert and `pipeline_runs` status update, never queried by PHP/UI. |
| `public/assets/js/pipeline.js` → `refreshFeatureSelectionUI()` (`L376-384`) | **Dead function** | Defined, never called anywhere in `pipeline.js` (step entry calls `renderFeatureSelectionSection()` directly). |
| `public/assets/js/pipeline.js` → `collectDeleteColumns()` (`L129-131`) | **Dead function** | Defined, never called. |
