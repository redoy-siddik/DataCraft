# DataCraft — Documentation Index

> Code-verified technical documentation set generated via read-only static analysis of the DataCraft repository. Every claim is anchored to source files using repo-relative paths and line ranges. Where runtime state could not be verified statically, items are explicitly marked `UNVERIFIED`.

## Snapshot Metadata

| Field | Value |
|-------|-------|
| **Product Name** | DataCraft |
| **Generation Date** | 2026-12-27 |
| **Repository Folder Name (as found)** | `Mission-Zero-DB-main` |
| **README Version** | v2.2 (dated August 2026 per `README.md:3`) |
| **Source File Count** | 38 tracked/application source & config files (excludes `.git/`, `.venv/`, `.idea/`, `storage/`, `bash.exe.stackdump`, and `Documents/`) |
| **Approx. Total Lines (source & config)** | 5,045 lines (including blank and comment lines) |
| **Declared Runtime Targets** | PHP 8.x, MySQL 8.0+, Python 3.10+ (`README.md:5,305-307`; exact installed runtime versions `UNVERIFIED` — static analysis only) |

### File Count & Lines by File Type

| Type / Language | Files | Total Lines | Key Locations |
|-----------------|------:|------------:|---------------|
| PHP (`.php`) | 24 | 1,363 | `app/config/`, `app/lib/`, `public/`, `public/api/` |
| JavaScript (`.js`) | 5 | 1,155 | `public/assets/js/` |
| CSS (`.css`) | 1 | 859 | `public/assets/css/style.css` |
| Markdown (`.md`) | 1 | 670 | `README.md` |
| Python (`.py`) | 1 | 575 | `python/process.py` |
| SQL (`.sql`) | 4 | 329 | `database/`, `database/migrations/` |
| Ignore config (`.gitignore`) | 1 | 86 | `.gitignore` |
| Requirements (`.txt`) | 1 | 8 | `python/requirements.txt` |
| **Total** | **38** | **5,045** | |

### Declared Python Dependencies (`python/requirements.txt`)

| Package | Version Constraint | Notes |
|---------|-------------------|-------|
| `numpy` | `>=2.0.0,<2.3.0` | ABI-matched comment with pandas (`python/requirements.txt:1`) |
| `pandas` | `>=2.2.0,<3.0` | Upper bound required by `ydata-profiling` |
| `scipy` | `>=1.11.0` | Used for `scipy.stats.zscore` |
| `scikit-learn` | `>=1.3.0` | Splits, encoders, scalers, RFE, RF/linear models, MI, CV |
| `ydata-profiling` | `>=4.6.0,<5` | Generates standalone HTML EDA reports |
| `openpyxl` | `>=3.1.0` | Engine for `.xlsx` Excel reads via pandas |
| `pyarrow` | `>=14.0.0` | Engine for `.parquet` reads via pandas |

> No `composer.json` or `package.json` exists in the repository; PHP and JS have zero external package dependencies.

---

## Document Manifest & Recommended Reading Order

| # | File | Purpose | Recommended Audience |
|---:|------|---------|----------------------|
| 0 | [`00_INDEX.md`](00_INDEX.md) | Manifest, snapshot metrics, dependency summary, reading order | Everyone (start here) |
| 1 | [`01_PROJECT_OVERVIEW.md`](01_PROJECT_OVERVIEW.md) | Verified product overview, features, real stack, entry points, branding note | New collaborators, planners |
| 2 | [`02_FILE_STRUCTURE.md`](02_FILE_STRUCTURE.md) | Full annotated repo tree, per-file line counts and exports, extra/dead/generated files | Developers navigating the repo |
| 3 | [`03_ARCHITECTURE.md`](03_ARCHITECTURE.md) | Layer diagram, PHP↔Python IPC mechanics, session/auth/access control, DB transaction flow | Backend & systems engineers |
| 4 | [`04_DATABASE.md`](04_DATABASE.md) | Complete DDL schema, ER diagram, triggers, procedures, views, seed data structure, script order | Data & backend engineers |
| 5 | [`05_API_REFERENCE.md`](05_API_REFERENCE.md) | Every endpoint under `public/api/` plus `download.php`, `report.php`, `logout.php` | Frontend, backend, QA |
| 6 | [`06_PYTHON_ENGINE.md`](06_PYTHON_ENGINE.md) | Complete `python/process.py` anatomy, CLI contract, config schema, algorithms, outputs | ML & Python engineers |
| 7 | [`07_FRONTEND.md`](07_FRONTEND.md) | Page-to-JS mapping, `pipelineState` schema, dynamic feature limits, exact form payload contract | Frontend engineers |
| 8 | [`08_CONFIG_SETUP_AND_RUNTIME.md`](08_CONFIG_SETUP_AND_RUNTIME.md) | Config constants, env vars, session/storage bootstrap, PHP extensions, verified setup steps | DevOps & local setup |
| 9 | [`09_DATA_FLOWS.md`](09_DATA_FLOWS.md) | Sequence diagrams for all 8 core user workflows with persistence touchpoints | Architects, reviewers |
| 10 | [`10_FINDINGS_AND_GAPS.md`](10_FINDINGS_AND_GAPS.md) | README-vs-code discrepancies, bugs, security issues, missing pieces, legacy-naming inventory, tech debt | Tech leads, security review |
| 11 | [`11_CHANGE_IMPACT_MAP.md`](11_CHANGE_IMPACT_MAP.md) | Change-surface playbooks and cross-file contract matrix (`pipeline.js` → `dashboard.php`) | Anyone planning modifications |

---

## Documentation Conventions

- **Paths & line numbers**: Repo-relative only (e.g., `app/lib/helpers.php:50-79`). Absolute machine paths are redacted/described structurally.
- **Secrets**: Credentials and hashes are redacted; seed data is described structurally only.
- **Unverified claims**: Marked `UNVERIFIED` with the reason static analysis could not confirm them.
- **Code snippets**: Embedded sparingly (≤ ~40 lines) for critical mechanics only (`runPythonScript`, `parsePythonJsonLine`, PSO fitness/scoring, split boundary).
