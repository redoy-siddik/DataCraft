# DataCraft — Change Impact Map

> Reference for planning future changes. Maps each common modification surface to every file/function that must change together, plus the full cross-file field-name contract matrix.

## Change-Surface Playbooks

### 1. Add a New Pipeline Step (e.g., Step 10 or inserting before/after Step 5–8)

| Layer | File & Function / Section | Required Change |
|-------|---------------------------|-----------------|
| **UI Shell** | `public/set-parameters.php` | Add `<section class="pipeline-step hidden" data-step="N">`, renumber `data-step`, `data-next`, `data-back`, copy on `L19` ("nine steps") |
| **Wizard JS** | `public/assets/js/pipeline.js` | Increment `TOTAL_STEPS` (`L4`); add keys to `pipelineState` (`L14-35`); update `captureFormState()`, `refreshDependentSections()`, `onStepEnter()`, `buildFormPayload()`; add render function |
| **API** | `public/api/process_pipeline.php` | Parse new `$_POST` key(s) into `$config` (`L46-87`); update validation if required |
| **Engine** | `python/process.py` → `run_pipeline()` | Read new key from `cfg`, apply at correct side of Step 4 split boundary (`L422-426`) |
| **History** | `app/lib/history.php` → `summarizePipelineConfig()` | Add human-readable summary fragment for the new config key |
| **Styles** | `public/assets/css/style.css` | Add any new section/control classes |
| **Docs / Seed** | `README.md`, `database/seed.sql` | Update step count & sample configs |

### 2. Add a New Feature-Selection Algorithm (Step 8)

| Layer | File & Function | Required Change |
|-------|-----------------|-----------------|
| **Wizard JS** | `public/assets/js/pipeline.js` | Add `<option>` in `renderFeatureSelectionSection()` (`L418-422`), param group div + toggle in `methodSelect` listener (`L447-458`), capture fields in `captureFormState()` (`L99-123`), update `updateFeatureSelectionLimits()` / `validateFeatureSelectionInputs()` if bounded |
| **API** | `public/api/process_pipeline.php` | Add alias normalization branch (`L68-77`) and forward new param keys into `$config['featureSelection']` (`L79-87`) |
| **Engine** | `python/process.py` | Implement `_new_algo_search()`, add method normalization & dispatch branch in `apply_feature_selection()` (`L326-376`), include metadata keys in return dict |
| **History** | `app/lib/history.php` → `summarizePipelineConfig()` | Map method key to display label at `L84` *(also fix existing missing `rfe` branch!)* |

### 3. Change the Pipeline Config Schema

Must keep **all 6 touchpoints** synchronized (and decide backward compatibility for historical rows in `pipeline_runs.config_json`):
1. `public/assets/js/pipeline.js`: `pipelineState`, `captureFormState()`, `buildFormPayload()`
2. `public/api/process_pipeline.php`: `$config` construction + `$jsonConfig` `(object)` casting (`L96-99`)
3. `python/process.py`: `run_pipeline()` & helper `cfg.get(...)` calls
4. `app/lib/history.php`: `summarizePipelineConfig()`
5. `public/api/profile_clean.php`: if `target_column` key changes (`L25`)
6. `database/seed.sql`: sample `config_json` strings (currently outdated)

### 4. Rebrand Remaining Strings to DataCraft

Follow every row in [`10_FINDINGS_AND_GAPS.md`](10_FINDINGS_AND_GAPS.md#4-legacy-naming-inventory):
- HTML `<title>` & `<h1>`: `public/index.php:13,18` (and optionally add `— DataCraft` suffix to `dashboard.php`, `raw-data.php`, `set-parameters.php`, `clean-data.php`, `profile.php`)
- CSS banner & comment: `public/assets/css/style.css:1,53` (`"Data Craft"` → `"DataCraft"`, or move into HTML partial)
- DB name (optional, breaking for existing installs): `app/config/db.php:15`, `database/schema.sql:1-3`, `database/seed.sql:1`, `database/queries.sql:1`, `database/migrations/001_profile_and_updates.sql:2`, `README.md:100,384,562,571`
- Repo/path refs: `app/config/config.php:17` (`PYTHON_BIN`), `README.md:142,486`
- Note: `.idea/Mission-Zero-DB-main.iml`, `modules.xml`, `workspace.xml` are local gitignored IDE files.

### 5. Swap Storage or Persist Artifacts Differently (e.g., S3/GCS or SQLite/Postgres)

- **Filesystem / object storage**:
  - Path constants: `app/config/config.php:9-13`
  - Auto-creation: `app/lib/helpers.php:40-48` (`ensureDirectories()`)
  - Raw write/read: `public/api/upload.php:25-39`, `public/api/dataset_info.php:21`, `public/api/profile_raw.php:27`
  - Config write/read: `public/api/process_pipeline.php:95-100,111`
  - Clean artifact write/read: `python/process.py:488-519`, `public/download.php:22-46`, `public/api/profile_clean.php:30-38`
  - Report write/read: `public/api/profile_raw.php:24-33`, `public/api/profile_clean.php:35-44`, `public/report.php:12-19`
  - Account delete cleanup: `public/api/profile.php:80-84`
- **Database engine**:
  - Connection & DSN: `app/config/db.php:13-24`
  - DDL & MySQL-specific syntax (`JSON`, `AUTO_INCREMENT`, `DELIMITER`, triggers, stored procedures, `ON UPDATE CURRENT_TIMESTAMP`): `database/schema.sql`, `database/migrations/001_profile_and_updates.sql`
  - Stored procedure call: `public/api/profile.php:57` (`CALL sp_update_user_profile(?, ?, ?)`)
  - MySQL error codes (`1045`, `1049`, `1146`, `23000`): `app/lib/helpers.php:126-159`

### 6. Make Pipeline / Profiling Execution Asynchronous (Queue / Worker)

| Component | Current Coupling | Required Change |
|-----------|------------------|-----------------|
| `public/api/process_pipeline.php` | Holds DB tx open across `exec()`; returns `train_rows`/`test_rows` synchronously | Insert `status='running'` & commit immediately; enqueue job with `run_id`, `raw_path`, `config_path`, `output_dir`; return `202` with `run_id` |
| `public/api/pipeline_status.php` | Already exists (unused!) — checks `$_SESSION['last_run_id']` | Extend to accept `?run_id=` (ownership-checked) and return progress/error/row counts |
| `database/schema.sql` | `pipeline_runs` lacks `error_message`, `train_rows`, `test_rows`, `started_at`, `completed_at`, `job_id` | Add migration columns + `'queued'` status if desired |
| `python/process.py` | Only prints final JSON to stdout | Worker updates DB directly or writes result JSON file; keep `run_pipeline()` callable cleanly |
| `public/assets/js/pipeline.js` | Single `await fetch()` expects immediate completion | Poll `api/pipeline_status.php` (or SSE/WebSocket) until `completed`/`failed`, then show banner |
| `public/api/profile_raw.php` & `profile_clean.php` | Synchronous `exec()` up to 300s | Optional: same queue pattern with polling in `upload.js` / `clean.js` |

---

## Cross-File Contract Table

Exact key names flowing from Wizard JS → PHP API → Config JSON → Python Engine → History Summarizer → Dashboard UI.

| `pipelineState` (`pipeline.js`) | FormData Key (`buildFormPayload`) | `$config` / JSON Key (`process_pipeline.php` & `process.py`) | `summarizePipelineConfig()` (`history.php`) | Rendered on `dashboard.php` (`history.js`) |
|----------------------------------|-----------------------------------|---------------------------------------------------------------|---------------------------------------------|--------------------------------------------|
| `missingValues` | `missing_values` | `missing_values` | Reads `missing_values` | `Missing values: <methods>` |
| *(DOM `#removeDuplicates`)* | `remove_duplicates` | `remove_duplicates` | Reads `remove_duplicates` | `Duplicates removed` |
| `caseNormalization` | `case_normalization` | `case_normalization` | Reads `case_normalization` | `Case normalization applied` |
| `deleteColumns` | `delete_columns` | `delete_columns` | Reads `delete_columns` | `Deleted N column(s)` |
| *(DOM `#targetColumn`)* | `target_column` | `target_column` *(also read by `profile_clean.php:25`)* | Reads `target_column` | `Target: <name>` |
| *(DOM `#trainPercent`)* | `train_percent` | `train_percent` | Reads `train_percent` | `Split: N% train` |
| `outlierIqr` | `outlier_iqr` | `outlier_iqr` | Reads `outlier_iqr` | `Outliers: ... IQR` |
| `outlierZscore` | `outlier_zscore` | `outlier_zscore` | Reads `outlier_zscore` | `Outliers: ... Z-Score` |
| `outlierWinsor` | `outlier_winsor` | `outlier_winsor` | Reads `outlier_winsor` | `Outliers: ... Winsorization` |
| `onehotColumns` | `onehot_columns` | `onehot_columns` | Reads `onehot_columns` | `Encoding: ... One-hot` |
| `labelEncodeColumns` | `label_encode_columns` | `label_encode_columns` | Reads `label_encode_columns` | `Encoding: ... Label` |
| `minmaxColumns` | `minmax_columns` | `minmax_columns` | Reads `minmax_columns` | `Scaling: ... MinMax` |
| `standardColumns` | `standard_columns` | `standard_columns` | Reads `standard_columns` | `Scaling: ... Standard` |
| `logTransformColumns` | `log_transform_columns` | `log_transform_columns` | Reads `log_transform_columns` | `Scaling: ... Log` |
| `featureSelection` | **`feature_selection`** *(snake_case)* | **`featureSelection`** *(camelCase)* | Reads `featureSelection` (**bugs: omits `rfe`!**) | `Feature Selection: Hybrid PSO \| Standard PSO, keep K` |
| `targetHandling` | `target_handling` | `target_handling` | Reads `target_handling` | `Target handling: <val>` |

### Navigation & Session-Gating Dependencies

| Gate / Session Key | Set By | Depends On | Controls |
|--------------------|--------|------------|----------|
| `$_SESSION['user_id']` | `app/lib/auth.php:30` | `POST api/auth.php?action=login` | `requireAuth()`, `apiRequireAuth()`, all ownership queries |
| `$_SESSION['last_dataset_id']` | `public/api/upload.php:45` | Successful upload | `raw-data.php` (`#rawVizBtn` enabled state), `api/dataset_info.php`, `api/process_pipeline.php` |
| `$_SESSION['last_run_id']` | `public/api/process_pipeline.php:122` | Completed `run_pipeline` | `nav.php` (`pipelineCompletedForUser()` → Clean Data link), `clean-data.php` access, `download.php`, `api/profile_clean.php`, `api/pipeline_status.php` |
| `showCleanDataNavLink()` | `public/assets/js/pipeline.js:594-608` | `out.success` from `process_pipeline.php` | Dynamically inserts `<a href="clean-data.php">` before `profile.php` inside `.nav-links` |
