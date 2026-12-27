# DataCraft — Project Overview

> Verified against source code. See [`10_FINDINGS_AND_GAPS.md`](10_FINDINGS_AND_GAPS.md) for every README-vs-code discrepancy and [`00_INDEX.md`](00_INDEX.md) for snapshot metadata.

## What DataCraft Does

**DataCraft** is a web-based tabular data preprocessing platform built around a 3-tier polyglot architecture (Vanilla JS frontend → PHP 8 session-gated API → MySQL 8 + synchronous Python 3 CLI engine). Users register an account, upload raw tabular datasets (`.csv`, `.json`, `.xls`, `.xlsx`, `.txt`, `.parquet`), optionally generate exploratory profiling reports, configure a 9-step preprocessing pipeline via a browser wizard, execute the pipeline synchronously on the server, inspect run history, and download ML-ready outputs (`X_train.csv`, `X_test.csv`, `y_train.csv`, `y_test.csv`, `combined.csv`, `separated.zip`) plus post-cleaning HTML profiling reports.

## Branding Note

- Current product name: **DataCraft** (rendered via CSS `body::before { content: "Data Craft"; }` in `public/assets/css/style.css:53`).
- Repository folder / course origin: locally named `Mission-Zero-DB-main` (commonly shortened to `Mission-Zero`; `"Mission-Zero-DB"` is a legacy database-course name).
- Remaining UI/DB strings still use older labels (e.g., `"Data Preprocessing Platform"` and database name `dms_preprocessing`); see the complete inventory in [`10_FINDINGS_AND_GAPS.md`](10_FINDINGS_AND_GAPS.md#legacy-naming-inventory).

## Verified Current Feature Set

| Area | Implemented Capability | Primary Source Files |
|------|------------------------|----------------------|
| **Authentication & Account** | Registration (bcrypt), login, logout, profile view, profile update (name, phone, password; email immutable), permanent account deletion | `public/index.php`, `public/profile.php`, `public/logout.php`, `public/api/auth.php`, `public/api/profile.php`, `app/lib/auth.php` |
| **Dataset Upload** | Drag-and-drop / file-picker upload for `.csv`, `.json`, `.xls`, `.xlsx`, `.txt`, `.parquet`; deferred ingestion (no parsing during upload) | `public/raw-data.php`, `public/assets/js/upload.js`, `public/api/upload.php` |
| **Raw Profiling** | On-demand `ydata-profiling` HTML report (explorative mode), saved to `storage/reports/` and recorded in `profiles` table | `public/api/profile_raw.php`, `public/report.php`, `python/process.py:61-65` |
| **9-Step Pipeline Wizard** | Interactive step-by-step configuration: missing values, deduplication, case normalization, column deletion, target selection, train/test split (50–95%), outliers (IQR/Z-score/Winsorization), encoding (One-Hot/Label), scaling (MinMax/Standard/Log), optional feature selection, target handling | `public/set-parameters.php`, `public/assets/js/pipeline.js`, `public/api/dataset_info.php`, `public/api/process_pipeline.php` |
| **Leakage-Controlled Execution** | Split executes at Stage 4; Stages 5–8 fit on training data only (`outlier`, `encoding`, `MinMax`/`Standard` scaling, `PSO`/`RFE` selection). *(Caveat: Log transform computes `min()` separately on train and test — see [`10_FINDINGS_AND_GAPS.md`](10_FINDINGS_AND_GAPS.md).)* | `python/process.py:385-530` |
| **Feature Selection** | Hybrid PSO (MI + swarm position), Standard PSO, Recursive Feature Elimination (RFE with Random Forest or Linear/Logistic Regression estimator) | `python/process.py:166-382` |
| **Artifact Export** | Writes `X_train.csv`, `X_test.csv`, `y_train.csv`, `y_test.csv`, `combined.csv` (with `_split` column), and `separated.zip`; served via `download.php` | `python/process.py:490-519`, `public/clean-data.php`, `public/download.php` |
| **Clean Profiling** | Merges split CSVs back into one DataFrame (without `_split`) and generates a `ydata-profiling` HTML report | `public/api/profile_clean.php`, `python/process.py:98-120` |
| **Run History** | Paginated per-user table of past runs with human-readable config summary badges (`summarizePipelineConfig`) | `public/dashboard.php`, `public/assets/js/history.js`, `public/api/history.php`, `app/lib/history.php` |
| **DB Audit Trail** | MySQL triggers automatically insert into `audit_logs` on dataset insert and `pipeline_runs.status` change (not surfaced in UI) | `database/schema.sql:75-92` |

## Technology Stack (Verified)

| Layer | Technology | Version / Spec | Verification Source |
|-------|------------|----------------|---------------------|
| **Frontend Markup / Style** | HTML5 + CSS3 | Vanilla, zero build step | `public/*.php`, `public/assets/css/style.css` |
| **Frontend Logic** | JavaScript | ES6+ (async/await, optional chaining, `DataTransfer`, `CSS.escape`) | `public/assets/js/*.js` |
| **Backend Web & API** | PHP | 8.x (`array_is_list()` in `process_pipeline.php:27,36,40` requires PHP 8.1+!) | `app/**/*.php`, `public/**/*.php` |
| **Database** | MySQL | 8.0+ (uses `JSON` column, `CHECK` constraints, triggers, stored procedures, view) | `database/schema.sql` — exact server version `UNVERIFIED` |
| **DB Driver** | PHP PDO (`pdo_mysql`) | Native prepared statements (`ATTR_EMULATE_PREPARES => false`) | `app/config/db.php:19-24` |
| **Scientific Engine** | Python | 3.10+ (declared in `README.md:5,306`; actual `.venv` version `UNVERIFIED`) | `python/process.py` |
| **Python Libraries** | `numpy`, `pandas`, `scipy`, `scikit-learn`, `ydata-profiling`, `openpyxl`, `pyarrow` | See exact bounds in [`00_INDEX.md`](00_INDEX.md#declared-python-dependencies-pythonrequirementstxt) | `python/requirements.txt:2-8` |

> **Version Catch:** `public/api/process_pipeline.php:27,36,40` calls `array_is_list()`, which was introduced in **PHP 8.1** (not PHP 8.0 as stated in `README.md:305`).

## Entry Points & How the App Is Served

- **Document root**: `public/` (no front controller or router; direct PHP script execution, e.g., `php -S localhost:8000 -t public` per `README.md:599`).
- **Unauthenticated entry**: `public/index.php` (redirects to `dashboard.php` if `$_SESSION['user_id']` is set).
- **Authenticated pages**: `dashboard.php`, `raw-data.php`, `set-parameters.php`, `clean-data.php` (additionally gated on `pipelineCompletedForUser()`), `profile.php`.
- **Binary / HTML utility routes**: `public/download.php`, `public/report.php`, `public/logout.php`.
- **JSON API routes**: 9 scripts under `public/api/` (cataloged in [`05_API_REFERENCE.md`](05_API_REFERENCE.md)).
- **CLI processing entry**: `python/process.py <command> [args...]` (never served directly over HTTP; invoked by `runPythonScript()` in `app/lib/helpers.php:50-79`).
- **Web server config**: No `.htaccess`, `nginx.conf`, `Dockerfile`, or `docker-compose.yml` exists in the repo; production hosting setup is `UNVERIFIED`.
