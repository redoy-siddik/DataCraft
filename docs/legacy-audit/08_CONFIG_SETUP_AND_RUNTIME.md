# DataCraft — Configuration, Setup & Runtime

> Verified from `app/config/config.php`, `app/config/db.php`, `app/lib/helpers.php`, `python/requirements.txt`, and `database/*.sql`. Environment-dependent values are marked clearly.

## Configuration Constants (`app/config/config.php`)

| Constant | Value / Formula | Env-Dependent? | Purpose |
|----------|-----------------|----------------|---------|
| `APP_ROOT` | `dirname(__DIR__, 2)` (`L8`) | Derived | Repo root path |
| `STORAGE_ROOT` | `APP_ROOT . '/storage'` (`L9`) | Derived | Base runtime storage directory |
| `RAW_UPLOAD_DIR` | `STORAGE_ROOT . '/uploads/raw'` (`L10`) | Derived | Uploaded raw dataset files |
| `CLEAN_UPLOAD_DIR` | `STORAGE_ROOT . '/uploads/clean'` (`L11`) | Derived | Per-run output folders (`run_{datasetId}_{ts}/`) |
| `REPORT_DIR` | `STORAGE_ROOT . '/reports'` (`L12`) | Derived | Generated `ydata-profiling` HTML reports |
| `CONFIG_DIR` | `STORAGE_ROOT . '/configs'` (`L13`) | Derived | Saved pipeline JSON configs |
| `PYTHON_DIR` | `APP_ROOT . '/python'` (`L14`) | Derived | Directory containing `process.py` |
| `BASE_URL` | `''` (`L16`) | Yes (subpath hosting) | Prefix for PHP redirects & `report_url` (ignored by relative JS/nav links!) |
| `PYTHON_BIN` | Hardcoded absolute Windows path pointing to project `.venv\Scripts\python.exe` (`L17`) | **Yes — non-portable** | Executable passed to `exec()` in `runPythonScript()` |
| `PLATFORM_GUIDE_URL` | Hardcoded Google Drive view URL (`L18`) | Yes (external link) | Rendered on `dashboard.php:23` ("How to Use This Platform") |
| Timezone | `date_default_timezone_set('Asia/Dhaka')` (`L20`) | Yes (deployment) | Affects PHP `time()` formatting & date functions |

## Database Environment Variables (`app/config/db.php:13-17`)

No `.env` parser exists; values are read directly via `getenv()`.

| Env Var | Default | Notes |
|---------|---------|-------|
| `DB_HOST` | `'127.0.0.1'` | MySQL server host |
| `DB_PORT` | `'3306'` | MySQL TCP port |
| `DB_NAME` | `'dms_preprocessing'` | Matches `database/schema.sql:1-3` |
| `DB_USER` | `'root'` | Default dev user |
| `DB_PASS` | `''` | Empty string by default (unset/env-provided in real setups) |

PDO options (`db.php:20-24`): `ERRMODE_EXCEPTION`, `DEFAULT_FETCH_MODE => FETCH_ASSOC`, `EMULATE_PREPARES => false`, DSN charset `utf8mb4`.

## Session, Timeout & Storage Bootstrap

- **Session bootstrap** (`app/config/config.php:4-6`): Calls `session_start()` unconditionally if `session_status() === PHP_SESSION_NONE`. Uses PHP's default `php.ini` session handler, cookie name (`PHPSESSID`), lifetime, and cookie flags (`UNVERIFIED` on host).
- **Execution timeout**:
  - `app/lib/helpers.php:52-53`: `@set_time_limit(300); @ini_set('max_execution_time', '300');`
  - Also repeated (without `@`) at top of `public/api/process_pipeline.php:3-4`, `profile_raw.php:3-4`, `profile_clean.php:3-4`.
- **Storage directory auto-creation**: `ensureDirectories()` (`helpers.php:40-48`) creates `RAW_UPLOAD_DIR`, `CLEAN_UPLOAD_DIR`, `REPORT_DIR`, and `CONFIG_DIR` with mode `0777` recursively if missing.
  - **Gap**: `ensureDirectories()` is only called in `public/api/upload.php:8` — **not** in `process_pipeline.php`, `profile_raw.php`, or `profile_clean.php`. If `storage/` subdirs are wiped after upload, config/report writes fail.

## PHP Extensions Used (Inferred from Code)

| Extension | Used For | Where |
|-----------|----------|-------|
| `pdo` + `pdo_mysql` | MySQL database access | `app/config/db.php` |
| `session` | PHP native sessions | `app/config/config.php:4-6` |
| `json` | `json_encode` / `json_decode` | `helpers.php`, `public/api/*.php` |
| `filter` | `filter_var(..., FILTER_VALIDATE_EMAIL)` | `app/lib/helpers.php:93` |
| `pcre` | `preg_replace`, `preg_match`, `preg_split` | `app/lib/helpers.php` |
| `standard` (`exec`, `password_*`, `escapeshell*`) | Python IPC, bcrypt, file I/O | `helpers.php`, `auth.php`, `profile.php` |

> Minimum PHP version inferred from code: **PHP 8.1+** (`array_is_list()` used in `public/api/process_pipeline.php:27,36,40`).

## Verified Setup & Run Steps

> Steps below are verified against source code and `README.md:540-605` (not executed during this read-only audit — actual host versions and `php.ini` upload limits `UNVERIFIED`).

1. **MySQL 8.0+ database initialization** (run in exact order):
   - Execute `database/schema.sql` (WARNING: drops existing `dms_preprocessing` DB first).
   - *(Optional)* Execute `database/seed.sql` — note seeded users cannot log in (placeholder hashes) and seeded `config_json` uses legacy keys.
   - Execute `database/migrations/001_profile_and_updates.sql` (required for `public/api/profile.php`).
2. **Python virtual environment & dependencies**:
   - Create/activate Python 3.10+ venv and install `python/requirements.txt` (`pip install -r python/requirements.txt`).
   - *(If supporting `.xls` uploads, `xlrd` must also be installed — absent from `requirements.txt`.)*
3. **Update `PYTHON_BIN` in `app/config/config.php:17`**:
   - Point `PYTHON_BIN` to the local Python executable (current committed value is a hardcoded Windows absolute path).
4. **Configure DB environment variables** (if different from `127.0.0.1:3306`, `dms_preprocessing`, `root`, empty password):
   - Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASS` in the shell launching PHP.
5. **Check `php.ini` limits (`UNVERIFIED` on host)**:
   - `upload_max_filesize` and `post_max_size` bound raw dataset uploads (no app-level cap exists in `upload.php`).
   - `extension=pdo_mysql` must be enabled.
6. **Start the built-in PHP dev server** (from repo root):
   - `php -S localhost:8000 -t public`
   - Visit `http://localhost:8000/index.php`.
7. **Ensure `storage/` is writable** by the PHP and Python processes (subdirectories auto-create on first upload).
