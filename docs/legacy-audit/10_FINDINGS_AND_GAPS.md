# DataCraft — Findings, Gaps & Tech Debt

> Code-verified audit only. Every claim cites exact repo-relative file and line references. **No fixes were applied** (read-only analysis).

## 1. README-vs-Code Discrepancy Table

| # | README Claim | Actual Code Reality | Evidence |
|---:|--------------|---------------------|----------|
| 1 | `stderr` debug logging keeps `stdout` JSON clean (`README.md:148-153,367`) | PHP appends `2>&1`, merging `stderr` back **into** `stdout`. Reverse line-scanning in `parsePythonJsonLine()` masks the issue. | `app/lib/helpers.php:64,161-177` |
| 2 | `trg_users_phone_format` strips whitespace, dashes, and parentheses (`README.md:164,447`) | Strips `' '`, `'-'`, and `'('` only — **misses closing `')'`**! Also `BEFORE INSERT` only (skipped on `UPDATE`). | `database/schema.sql:65-70` |
| 3 | `api/profile_raw.php` takes no input (uses session), returns `report_path` (`README.md:464`) | Requires `$_POST['dataset_id']` (422 if missing) and returns `report_url`. | `public/api/profile_raw.php:11,35` |
| 4 | `api/profile_clean.php` returns `report_path` (`README.md:467`) | Returns `report_url`. | `public/api/profile_clean.php:46` |
| 5 | `api/history.php` returns `{data, pagination}` (`README.md:469`) | Returns `{runs, pagination}`. | `public/api/history.php:53-62` |
| 6 | `api/profile.php` is GET/POST returning `profile` (`README.md:470`) | Supports `GET`, `POST` (plus `current_password`/`new_password`), and **`DELETE`** (deletes account); returns `user`. | `public/api/profile.php:12-85` |
| 7 | `api/auth.php?action=register` returns `{success}` (`README.md:462`) | Returns `{success, message}` on 200 or `{success:false, errors:{...}}` on 422/409. | `public/api/auth.php:27-41` |
| 8 | `api/dataset_info.php` returns `{success, columns, row_count}` (`README.md:465`) | Also returns `dataset_id` and `has_missing`. | `public/api/dataset_info.php:26-32` |
| 9 | `api/pipeline_status.php` checks "active dataset run" (`README.md:468`) | Checks `$_SESSION['last_run_id']` only and also returns `run_id` when set. | `public/api/pipeline_status.php:9-23` |
| 10 | Stratified train/test split (`README.md:45`) | `train_test_split(X, y, train_size=train_pct, random_state=42)` — **no `stratify=` parameter**. | `python/process.py:424-426` |
| 11 | PHP 8.0+ required (`README.md:305`) | Calls `array_is_list()`, which requires **PHP 8.1+**. | `public/api/process_pipeline.php:27,36,40` |
| 12 | Stack table lists `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10`, `scikit-learn >= 1.2`, `ydata-profiling >= 4.0` (`README.md:308-312`) | Actual `requirements.txt`: `numpy>=2.0.0,<2.3.0`, `pandas>=2.2.0,<3.0`, `scipy>=1.11.0`, `scikit-learn>=1.3.0`, `ydata-profiling>=4.6.0,<5`, `openpyxl>=3.1.0`, `pyarrow>=14.0.0`. | `python/requirements.txt:2-8` |
| 13 | "Update `PYTHON_BIN` if `python` is not in PATH" (`README.md:591`) | `PYTHON_BIN` is hardcoded to an absolute Windows `.venv\Scripts\python.exe` path with no `PATH` lookup. | `app/config/config.php:17` |
| 14 | PHP "strictly enforces strict typing (`declare(strict_types=1);`)" (`README.md:668`) | **7 of 9** pages in `public/*.php` omit `declare(strict_types=1);` (`clean-data`, `dashboard`, `index`, `logout`, `profile`, `raw-data`, `set-parameters`). | `public/*.php` |
| 15 | `public/report.php` described as "HTML report viewer shell" (`README.md:531`) | Raw `readfile()` passthrough with no HTML wrapper and no ownership check. | `public/report.php:1-19` |
| 16 | `README.md:45` omits `PLATFORM_GUIDE_URL` | Hardcoded external Google Drive link rendered on dashboard, undocumented in README. | `app/config/config.php:18`, `public/dashboard.php:23` |
| 17 | `README.md:142` links to a local absolute `file:///` path pointing to `Mission-Zero-DB-main/app/lib/helpers.php#L50-L79` | Breaks for all other developers/environments. | `README.md:142` |
| 18 | `README.md:616-650` highlights RFE across v2.2 | `summarizePipelineConfig()` **never checks for `rfe`** — mislabels RFE runs as `"Standard PSO"`. | `app/lib/history.php:84` |
| 19 | `README.md:486-540` project tree omits extra root files | Omits `bash.exe.stackdump`, `.idea/`, `.venv/`, and pre-existing `Documents/`. | Repo root |

---

## 2. Proven Bugs, Edge Cases & Security Concerns

### Security Findings

| Severity | Finding | Evidence |
|----------|---------|----------|
| **High** | **IDOR / Broken Access Control on `report.php`**: Any authenticated user can read any other user's profiling report by guessing `raw_profile_{id}_{ts}.html` or `clean_profile_{id}_{ts}.html`. `profiles` ownership is never checked. | `public/report.php:5-19` |
| **High** | **Stored/Reflected XSS in `pipeline.js`**: Dataset column names (`col.name`) are interpolated unescaped into `innerHTML` across Steps 1, 2, 3, 5, 6, 7, 9 (`renderMissingSection`, `renderCaseNormSection`, `renderDeleteFeaturesSection`, `checkboxList`, `renderTargetSelect`, `renderTargetHandling`). | `public/assets/js/pipeline.js:189-192,218-221,243-246,259-263,496,527` |
| **Medium** | **Same-origin inline HTML serving on `report.php`**: Serves third-party-generated HTML reports on the same origin as `PHPSESSID` with no CSP or sandboxed iframe. *(Whether `ydata-profiling` escapes all cell strings is `UNVERIFIED`.)* | `public/report.php:18-19` |
| **Medium** | **No CSRF protection** on any state-changing endpoint (`auth.php`, `upload.php`, `process_pipeline.php`, `profile.php`, `profile_raw.php`, `profile_clean.php`, `logout.php`). | `public/api/*.php`, `public/logout.php` |
| **Medium** | **Session hygiene**: No `session_regenerate_id(true)` on login (fixation risk); no explicit `HttpOnly`/`SameSite`/`Secure` cookie flags; `logout.php` calls `session_destroy()` without clearing `$_SESSION` or cookie. | `app/config/config.php:4-6`, `app/lib/auth.php:30`, `public/logout.php:3` |
| **Medium** | **Raw exception leak**: `catch (Throwable $e)` returns `$e->getMessage()` directly to clients in `process_pipeline.php`. Non-zero Python exit returns raw merged stdout+stderr (paths, tracebacks). | `public/api/process_pipeline.php:132`, `app/lib/helpers.php:70-72` |
| **Low–Med** | **Windows `escapeshellarg()` mangling**: `escapeshellarg()` on Windows replaces `%`, `!`, `"` with spaces — column names containing those chars break `profile_clean_splits`. (Classic shell injection is mitigated by `escapeshellarg()`.) | `app/lib/helpers.php:60-64` |
| **Low** | **Upload validation gaps**: Extension-only check (no MIME/magic-byte check, no app-level file size cap beyond `php.ini`). `report.php` lacks `.html` allowlist and `realpath()` prefix check (though `basename()` blocks `../`). | `public/api/upload.php:18-23`, `public/report.php:7-16` |
| **Low** | **SQL Injection surface**: **None found.** All SQL queries use PDO prepared statements with `PDO::ATTR_EMULATE_PREPARES => false`. | `app/config/db.php:23`, `public/api/*.php`, `app/lib/*.php` |

### Functional Bugs & Edge Cases

| Area | Issue | Evidence |
|------|-------|----------|
| **Dashboard History** | `rfe` runs are displayed as `"Standard PSO"`. | `app/lib/history.php:84` |
| **Data Leakage / Log Transform** | `apply_log_transform()` computes `min_v = series.min()` **independently** on `X_train` vs `X_test` (and `y_train` vs `y_test`), applying incompatible shifts/transforms between splits. | `python/process.py:159-164,466-468,478-480` |
| **Outlier Z-Score** | `zscore(..., nan_policy="omit")` yields `NaN` for missing values and zero-variance columns; `(z < 3).all(axis=1)` silently drops all affected rows (or the entire training set!). | `python/process.py:136-146` |
| **Label Encoding NaNs** | `X_train[c].astype(str)` and `y_train.astype(str)` turn missing values into the literal category `"nan"`. | `python/process.py:450,482` |
| **Pre- vs Post-OneHot FS Limit** | UI caps `targetCount` at pre-encoding predictor count (`usableFeatureCount()`), while Python runs feature selection *after* One-Hot expansion. | `public/assets/js/pipeline.js:158-161`, `python/process.py:442-473` |
| **DB Transaction Hold** | `beginTransaction()` stays open across the entire synchronous 0–300s Python subprocess. On `Throwable`, `rollBack()` deletes the `running` row while leaving config JSON & partial output dirs orphaned. | `public/api/process_pipeline.php:104-133` |
| **Config DB vs Disk Divergence** | Disk JSON casts `missing_values`/`case_normalization` to `(object)` (`{}`), DB `config_json` encodes empty PHP arrays as `[]`. | `public/api/process_pipeline.php:96-107` |
| **1-Second Filename Collision** | `time()` used for config JSON, run dir, and report filenames — concurrent/rapid runs overwrite each other. | `public/api/process_pipeline.php:95,101`, `profile_raw.php:25`, `profile_clean.php:35` |
| **`audit_logs` Overflow** | `CONCAT('Dataset uploaded: ', NEW.original_name)` = up to 273 chars into `VARCHAR(255)` — fails inserts in strict SQL mode for long filenames. | `database/schema.sql:60,76-77` |
| **Missing HTTP Method Checks** | `process_pipeline.php`, `profile_raw.php`, `profile_clean.php`, `dataset_info.php`, `pipeline_status.php` accept any HTTP verb. | `public/api/*.php` |
| **Missing Server Validation** | `train_percent` has no 50–95/0–100 check; `target_handling` has no allowlist; `target_column` not checked against `delete_columns`. | `public/api/process_pipeline.php:51,59,89-91` |
| **Orphaned Storage on Account Delete** | `DELETE api/profile.php` deletes DB rows (cascade) but never removes files in `storage/`. | `public/api/profile.php:80-84` |
| **Session-Bound Downloads & Gate** | `download.php` and `clean-data.php` only work for `$_SESSION['last_run_id']`; old runs in History cannot be downloaded, and re-logging hides Clean Data. | `public/download.php:8`, `app/lib/nav.php:6-17` |
| **`ensureDirectories()` Coverage** | Called only in `upload.php`, not in `process_pipeline.php`, `profile_raw.php`, or `profile_clean.php`. | `public/api/upload.php:8` |
| **`queries.sql` Broken Post-Migration** | Calls `sp_update_user_profile` with 4 args instead of 3. | `database/queries.sql:55` |
| **`seed.sql` Incompatible** | Placeholder non-valid bcrypt hashes + legacy `config_json` keys unrecognized by `history.php`/`process.py`. | `database/seed.sql:3-23,46-66` |
| **`sp_dataset_summary` Inflation** | Dual `LEFT JOIN` multiplies rows, inflating `SUM(pr.status = 'completed')`. | `database/schema.sql:101-114` |
| **`.xls` Dependency Gap** | Code accepts `.xls` but `requirements.txt` omits `xlrd`. | `python/process.py:36`, `python/requirements.txt` |

---

## 3. Missing Pieces

- **Automated tests**: Zero PHPUnit, pytest, or JS tests.
- **CI/CD**: No `.github/workflows/`, Makefile, or task runner.
- **Packaging / Dependency locks**: No `composer.json`, `package.json`, `poetry.lock`, or pinned `requirements.lock`.
- **`.env` loading**: Uses raw `getenv()` with no `.env` loader or `.env.example`.
- **Structured logging / monitoring**: No app log file; `stderr` timing logs from Python are swallowed into the IPC buffer.
- **History actions**: No way to inspect config details, re-run, delete, or download artifacts from past runs.
- **Clean-up / retention**: No garbage collection for old reports, configs, or orphaned run directories.

---

## 4. Legacy Naming Inventory

> Complete repo-wide scan for `"Mission-Zero"`, `"Mission-Zero-DB"`, `"DB-main"`, `"dms_preprocessing"`, `"Data Preprocessing Platform"`, and `"Data Craft"` (excluding `.git/`, `.venv/`, `storage/`).

| File:Line | Exact Legacy / Branding Reference | Action Needed for DataCraft Rebrand |
|-----------|------------------------------------|-------------------------------------|
| `README.md:1,5` | `# Web-Based Data Preprocessing Platform` | Update title & intro to DataCraft |
| `README.md:100,384,562,571` | `dms_preprocessing` | Update if DB renamed |
| `README.md:142` | Local absolute `file:///` URL containing `Mission-Zero-DB-main` (redacted) | Replace with repo-relative path `app/lib/helpers.php` |
| `README.md:486` | `Mission-Zero-DB-main/` | Update repo folder label |
| `app/config/config.php:17` | Hardcoded absolute Windows path containing `Mission-Zero-DB-main` | Replace with env var / dynamic venv lookup |
| `app/config/db.php:15` | `getenv('DB_NAME') ?: 'dms_preprocessing'` | Rename default (if DB renamed) |
| `database/schema.sql:1-3` | `dms_preprocessing` (`DROP`/`CREATE`/`USE`) | Rename if DB renamed |
| `database/seed.sql:1` | `USE dms_preprocessing;` | Rename if DB renamed |
| `database/queries.sql:1` | `USE dms_preprocessing;` | Rename if DB renamed |
| `database/migrations/001_profile_and_updates.sql:2` | `USE dms_preprocessing;` | Rename if DB renamed |
| `public/index.php:13` | `<title>Login - Data Preprocessing Platform</title>` | Change to `Login - DataCraft` |
| `public/index.php:18` | `<h1>Data Preprocessing Platform</h1>` | Change to `DataCraft` |
| `public/assets/css/style.css:1` | `/* Data Preprocessing Platform — UI only */` | Update CSS header comment |
| `public/assets/css/style.css:53` | `content: "Data Craft";` | Change to `"DataCraft"` (or move to HTML `<header>`) |
| `.idea/Mission-Zero-DB-main.iml:7` | Hardcoded absolute path containing `Mission-Zero-DB-main` | IDE local file (gitignored) |
| `.idea/modules.xml:5` | `Mission-Zero-DB-main.iml` | IDE local file (gitignored) |
| `.idea/workspace.xml:29` | Hardcoded absolute path containing `Mission-Zero-DB-main` | IDE local file (gitignored) |

*(Note: `public/dashboard.php`, `raw-data.php`, `set-parameters.php`, `clean-data.php`, `profile.php` have generic `<title>` tags without any product name suffix.)*

---

## 5. Tech-Debt Inventory (Ranked by Risk)

| Rank | Item | Risk | Scope |
|---:|------|------|-------|
| 1 | `report.php` missing ownership check (IDOR) + same-origin HTML | **Critical** | `public/report.php` |
| 2 | Unescaped `col.name` in `pipeline.js` `innerHTML` (XSS) | **High** | `public/assets/js/pipeline.js` |
| 3 | Hardcoded machine-specific `PYTHON_BIN` path | **High** (portability) | `app/config/config.php:17` |
| 4 | Long-held DB transaction across 300s Python `exec()` | **High** (concurrency) | `public/api/process_pipeline.php:104-133` |
| 5 | `apply_log_transform()` independent test `min()` (leakage/skew bug) | **Medium–High** | `python/process.py:159-164,466-468,478-480` |
| 6 | No CSRF tokens & no session ID regeneration on login | **Medium** | `app/lib/auth.php`, `public/api/*.php` |
| 7 | `outlier_zscore` silent mass row drop on NaN / constant col | **Medium** | `python/process.py:136-146` |
| 8 | Zero automated tests / CI | **Medium** | Whole repo |
| 9 | Synchronous execution blocks PHP worker up to 300s | **Medium** (UX/scale) | `helpers.php`, `process_pipeline.php` |
| 10 | `history.php` mislabels `rfe` runs as `Standard PSO` | **Low–Med** | `app/lib/history.php:84` |
| 11 | `time()` filename collisions & missing `ensureDirectories()` calls | **Low–Med** | `public/api/*.php` |
| 12 | Dead code (`pipeline_status.php`, `profile_clean` cmd, `LegacyRNG`, `encoders` dict, `refreshFeatureSelectionUI`, `collectDeleteColumns`, `bash.exe.stackdump`) | **Low** | Multiple files |
