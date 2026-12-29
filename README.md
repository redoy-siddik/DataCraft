# DataCraft — by Mission-Zero

Offline, per-user Windows desktop workbench for teaching leakage-safe tabular
machine learning preprocessing in AI labs. Students upload datasets (or import
bundled synthetic teaching datasets), configure a guided 9-step pipeline wizard,
inspect profiling reports safely inside the app, and export reproducible,
ML-ready train/test splits.

## Key Features

- **100% Offline Desktop App**: `pywebview` (Edge WebView2) wrapping a localhost-only
  FastAPI server (`127.0.0.1`). Zero CDN links, zero external fonts, zero cloud calls.
- **Leakage-Safe 9-Step Engine**: Fit-on-train discipline enforced across outlier
  bounds, encoders, scalers, log shifts, feature selection, and target transforms,
  finished with a strict ML-readiness gate (zero `NaN` / `inf` allowed in exports).
- **Multi-Account Local Isolation**: Username + password accounts (`argon2id`
  hashing, signed HttpOnly cookies with server-side `session_id` rotation, CSRF
  double-submit protection, ownership-scoped queries returning `404` across users).
- **Built-In Educational Layer**: Collapsible *"Why this matters"* notes on every
  wizard step, plain-language warning explainers on every run, a 9-article Learn hub
  + Glossary, and 3 bundled synthetic teaching datasets.
- **Reproducible Exports**: Deterministic CSV splits (`X_train`, `X_test`, `y_train`,
  `y_test`, `combined.csv`), fixed-timestamp `separated.zip`, and `manifest.json`
  capturing library versions, SHA-256 fingerprint, canonical config, and warnings.
- **Self-Healing Upgrades**: Per-user Inno Setup installer force-overwrites assets,
  server sends strict cache headers + `?v=` asset/module busting, and the desktop
  shell auto-purges WebView2 HTTP caches on version change while keeping user data.

## Architecture

```mermaid
flowchart LR
    UI["Web UI (web/)\nVanilla ES modules + CSS\nNo build step, offline"]
    Shell["Desktop Shell\npywebview (WebView2)\nSingle-instance mutex"]
    API["FastAPI Server (127.0.0.1)\nAuth / CSRF / Job Worker\nCSP + Cache Busting"]
    Engine["Python Engine (datacraft.engine)\nPure library + PipelineConfig\n9-step leakage-safe pipeline"]
    DB[("SQLite (WAL)\ndatacraft.db")]
    FS[("Local Data Root\n%LOCALAPPDATA%\\DataCraft")]

    Shell --> UI
    Shell --> API
    UI -->|HTTP + CSRF + Cookies| API
    API --> Engine
    API --> DB
    API --> FS
    Engine -->|CSVs, ZIP, HTML, manifest| FS
```

## Supported Formats (v1)

| Format | Extension | Notes |
|--------|-----------|-------|
| CSV | `.csv` | Standard comma-separated values |
| JSON | `.json` | Tabular JSON records |
| Excel | `.xlsx` | Via `openpyxl` (legacy `.xls` intentionally dropped) |
| Text | `.txt` | Auto-delimiter detection with `\t` fallback |
| Parquet | `.parquet` | Via `pyarrow` |

## 9-Step Pipeline & Leakage Boundary

1. **Quality (full dataset)**: Missing values (`none` / `delete` / `flag` / `mean` / `median` / `mode`), duplicate removal (`keep="first"`), case normalization.
2. **Delete Columns**: Drop IDs, timestamps, or leaky columns.
3. **Target Column**: Separate `y`; authoritative classification vs regression detection.
4. **Train / Test Split *(leakage boundary)***: Configurable 50–95% split with `random_state` and classification-only stratification.
5. **Outliers**: Deterministic order **IQR → Z-score → Winsorize**. Row drops on train only (NaN rows kept; constant/all-NaN cols guarded); Winsorize clips both splits with training bounds.
6. **Encoding**: Train-fit one-hot (`dtype="int8"`, unseen → all zeros) and label encoding (`"<MISSING>"` sentinel, unseen → `-1`).
7. **Scaling**: Train-fit Min-Max, Standard, and single-shift natural Log transform (test values below `train_min` clipped + warned).
8. **Feature Selection**: Post-encoding, train-only Hybrid PSO, Standard PSO, or RFE (auto-clamped `target_count` with warning).
9. **Target Handling**: `none`, train-fit `log` (numeric only), or `label`.
10. **Final ML-Readiness Gate**: Rejects any remaining `NaN` or `inf` with offending column names and remediation guidance.

## Educational Layer

- **3 Synthetic Teaching Datasets** (`src/datacraft/demo_data/`):
  - `student_performance.csv` — classification (NaNs, duplicates, mixed case)
  - `house_prices.csv` — regression (right-skewed target, mixed features)
  - `telecom_churn.csv` — classification (multiple categoricals, mild imbalance)
- **In-App Guides**: Collapsible *"Why this matters"* cards in every wizard step, plain-language warning explainer cards on Run Detail, and the `#/learn` hub.
- See [Student Guide (10-Minute First Run)](docs/student-guide.md).

## Screenshots

> *Place screenshots in `docs/screenshots/` when captured from the installed app.*

- `docs/screenshots/dashboard.png` — Dashboard KPI overview (light mode)
- `docs/screenshots/wizard.png` — 9-step preprocessing wizard
- `docs/screenshots/review.png` — Human-readable grouped Review cards
- `docs/screenshots/report.png` — In-app sandboxed profiling report viewer

## Installing (Students & Lab PCs)

1. Download **`DataCraftSetup-1.0.0-x64.exe`** (from GitHub Releases when public, or from your lab instructor's shared drive / USB).
2. Double-click the installer — **no administrator rights** and **no internet** are required.
3. If Windows SmartScreen displays *"Windows protected your PC"*, click **More info → Run anyway** (see [Lab IT Note](docs/desktop.md#lab-it-note)).
4. Launch **DataCraft** from the Start Menu (or optional Desktop shortcut).

App binaries install to `%LOCALAPPDATA%\Programs\DataCraft`. All user accounts,
datasets, runs, reports, and logs stay inside `%LOCALAPPDATA%\DataCraft`.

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

Run in browser dev mode (`http://127.0.0.1:8765/`):

```powershell
.venv\Scripts\python.exe scripts\dev.py
```

Run the desktop shell from source:

```powershell
.venv\Scripts\python.exe scripts\run_desktop.py
```

## Building the Windows Installer

See [docs/desktop.md](docs/desktop.md) for prerequisites, icon generation,
PyInstaller build, WebView2 redistributable download, Inno Setup compilation, and
manual QA checklist.

## Repository Structure

```text
DataCraft/
├── branding/               # logo.jpg (preserved)
├── docs/                   # api.md, decisions.md, desktop.md, release.md, student-guide.md, ui.md, legacy-audit/
├── packaging/              # entry.py, datacraft.spec, installer.iss, make_icons.py, icon.ico/png
├── scripts/                # dev.py (browser), run_desktop.py (pywebview)
├── src/datacraft/
│   ├── __init__.py         # __version__ = "1.0.0"
│   ├── paths.py            # platformdirs + DATACRAFT_HOME override
│   ├── resources.py        # frozen-safe sys._MEIPASS resolver
│   ├── demo_data/          # 3 bundled synthetic teaching CSVs
│   ├── engine/             # pure preprocessing engine + frozen PipelineConfig
│   ├── server/             # FastAPI API, auth/CSRF, SQLite WAL, job worker
│   └── desktop/            # pywebview shell, single-instance mutex, cache purge
├── tests/                  # engine, server, web/offline, and desktop unit tests
└── web/                    # no-build-step offline SPA (HTML, CSS, vanilla ES modules)
```

## Provenance

DataCraft is a ground-up desktop rebuild of the original **Mission-Zero** PHP/MySQL
course project. The legacy system audit is preserved in
[`docs/legacy-audit/`](docs/legacy-audit/), and intentional correctness fixes over
the legacy engine are documented in [`docs/decisions.md`](docs/decisions.md).

## License

MIT — Copyright (c) Mission-Zero. See [LICENSE](LICENSE).
