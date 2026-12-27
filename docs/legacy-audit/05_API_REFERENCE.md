# DataCraft — API Reference

> Complete reference for all 9 JSON endpoints under `public/api/` plus the 3 non-JSON controller scripts (`public/download.php`, `public/report.php`, `public/logout.php`). Every response shape, status code, parameter, and side effect is taken directly from code.

## Summary Matrix

| Endpoint | Enforced Method | Auth Gate | Python Command | Documented in README? |
|----------|-----------------|-----------|----------------|-----------------------|
| `api/auth.php?action=login` | `POST` | None | None | Yes |
| `api/auth.php?action=register` | `POST` | None | None | Yes |
| `api/upload.php` | `POST` | `apiRequireAuth()` | None | Yes |
| `api/profile_raw.php` | **Any** (reads `$_POST`) | `apiRequireAuth()` | `profile_raw` | Yes (params & output wrong) |
| `api/dataset_info.php` | **Any** | `apiRequireAuth()` | `dataset_info` | Yes (missing fields) |
| `api/process_pipeline.php` | **Any** (reads `$_POST`) | `apiRequireAuth()` | `run_pipeline` | Yes (method & nullables) |
| `api/profile_clean.php` | **Any** | `apiRequireAuth()` | `profile_clean_splits` | Yes (output key wrong) |
| `api/pipeline_status.php` | **Any** | `apiRequireAuth()` | None | Yes (unused by UI) |
| `api/history.php` | `GET` | `apiRequireAuth()` | None | Yes (output key wrong) |
| `api/profile.php` | `GET` / `POST` / `DELETE` | `apiRequireAuth()` | None | Partial (`DELETE` & pwd omitted) |
| `download.php` | **Any** (reads `$_GET`) | `requireAuth()` | None | Not in §11 table |
| `report.php` | **Any** (reads `$_GET`) | `requireAuth()` | None | Not in §11 table |
| `logout.php` | **Any** | None | None | Not in §11 table |

---

## JSON API Endpoints (`public/api/`)

All `apiRequireAuth()` failures return `401 {"success": false, "message": "Unauthorized"}`.

### 1. `public/api/auth.php`

- **Auth**: Public (no session required).
- **Routing**: Query param `$_GET['action']`. Any other action/method → `404 {"success": false, "message": "Invalid route"}`.

#### `POST api/auth.php?action=login`
- **Inputs (`$_POST`)**: `email` (trimmed string), `password` (string).
- **Validation**: None beyond `password_verify()` against DB row.
- **Success (`200`)**: `{"success": true}`
- **Error (`400`)**: `{"success": false, "message": "Invalid credentials"}`
- **Side effects**: Sets `$_SESSION['user_id'] = (int)$user['id']` (does not regenerate session ID).

#### `POST api/auth.php?action=register`
- **Inputs (`$_POST`)**: `username` (trimmed), `email` (trimmed), `phone` (trimmed), `password`.
- **Validation (`validateRegistrationFields`, `helpers.php:84-106`)**:
  - `username`: required, `strlen >= 3`.
  - `email`: required, `FILTER_VALIDATE_EMAIL`.
  - `phone`: required, after stripping `[\s\-()]` matches `/^\+?[0-9]{7,15}$/`.
  - `password`: required, `strlen >= 8`.
- **Success (`200`)**: `{"success": true, "message": "Account created"}`
- **Errors**:
  - `422`: `{"success": false, "errors": {"username"|"email"|"phone"|"password": "..."}}`
  - `409`: `{"success": false, "errors": {"username"|"email"|"phone"|"_form": "..."}}` (duplicate via `mapDuplicateUserError`)
  - `500`: `{"success": false, "message": "Registration failed"}`
- **Side effects**: Inserts row into `users` (`PASSWORD_BCRYPT` hash); fires `trg_users_phone_format`.

---

### 2. `public/api/upload.php`

- **Method**: `POST` enforced (`405` otherwise). **Auth**: `apiRequireAuth()`.
- **Inputs (`multipart/form-data`)**: `$_FILES['dataset']`.
- **Validation**: File present & `error === UPLOAD_ERR_OK` (`400`); lowercased extension of `sanitizeFileName($original)` in `['csv','json','xls','xlsx','txt','parquet']` (`422`). No MIME check, no app-level file size cap.
- **Success (`200`)**: `{"success": true, "dataset_id": <int>}`
- **Errors**: `400 "Upload failed"`, `405 "Method not allowed"`, `422 "Unsupported file type"`, `500 "Could not save file"`, `500 <apiDatabaseErrorMessage>`.
- **Side effects**: Calls `ensureDirectories()`; saves file as `storage/uploads/raw/raw_{uniqid('', true)}_{sanitized}`; inserts `datasets` row (fires `trg_dataset_audit`); unlinks file on `PDOException`; sets `$_SESSION['last_dataset_id'] = $datasetId`.

---

### 3. `public/api/profile_raw.php`

- **Method**: Not checked (reads `$_POST`). **Auth**: `apiRequireAuth()`. **Timeout**: 300s.
- **Inputs (`$_POST`)**: `dataset_id` (int, `> 0`).
- **Validation**: `dataset_id <= 0` (`422`); dataset must exist and match `user_id` (`404`).
- **Python**: `runPythonScript('process.py', ['profile_raw', $dataset['raw_path'], $reportPath])`.
- **Success (`200`)**: `{"success": true, "report_url": "/report.php?f=<url-encoded reportName>"}` *(note: `BASE_URL` is `''` by default)*.
- **Errors**: `422 "dataset_id is required"`, `404 "Dataset not found"`, `500 <python msg or "Profiling failed">`.
- **Side effects**: Writes `storage/reports/raw_profile_{datasetId}_{time()}.html`; inserts row in `profiles` (`profile_type='raw'`, `run_id=NULL`).

---

### 4. `public/api/dataset_info.php`

- **Method**: Not checked (called via `GET` from `pipeline.js:781`). **Auth**: `apiRequireAuth()`.
- **Inputs**: None (uses `$_SESSION['last_dataset_id']`).
- **Validation**: `last_dataset_id <= 0` (`422`); dataset row owned by user (`404`).
- **Python**: `runPythonScript('process.py', ['dataset_info', $dataset['raw_path']])`.
- **Success (`200`)**:
  ```json
  {
    "success": true,
    "dataset_id": 12,
    "columns": [{"name": "col", "type": "numerical", "missing": 0}],
    "has_missing": false,
    "row_count": 100
  }
  ```
- **Errors**: `422 "Please upload a dataset first"`, `404 "Dataset not found"`, `500 <python msg or "Failed to read dataset">`.
- **Side effects**: None (read-only).

---

### 5. `public/api/process_pipeline.php`

- **Method**: Not checked (reads `$_POST`). **Auth**: `apiRequireAuth()`. **Timeout**: 300s.
- **Inputs (`$_POST` — FormData or form-encoded)**:
  - `missing_values`: JSON object string (or assoc array) → `{col: "none"|"delete"|"mean"|"median"|"mode"|"flag"}`
  - `remove_duplicates`: `"1"` for `true`, else `false` (default `"1"`)
  - `case_normalization`: JSON object string → `{col: "none"|"upper"|"lower"}`
  - `delete_columns`: JSON array string → `string[]`
  - `target_column`: string, trimmed (**required**, `422` if empty)
  - `train_percent`: float (default `80`; **no server-side bounds check!**)
  - `outlier_iqr`, `outlier_zscore`, `outlier_winsor`: JSON array strings
  - `onehot_columns`, `label_encode_columns`: JSON array strings
  - `minmax_columns`, `standard_columns`, `log_transform_columns`: JSON array strings
  - `target_handling`: string (default `'none'`; no allowlist check)
  - `feature_selection`: JSON object string with `enabled`, `method` (`hybrid`|`hybrid_pso`|`standard`|`standard_pso`|`rfe`|`recursive_feature_elimination`; normalized to `hybrid`|`standard`|`rfe`), `particles` (clamped 5–50, default 20), `iterations` (clamped 5–100, default 30), `targetCount` (min 1, default 10), `rfe_step` (alias `step`, min 1, default 1), `rfe_estimator` (alias `estimator`, default `'rf'`).
- **Python**: `runPythonScript('process.py', ['run_pipeline', $dataset['raw_path'], $configFile, $outputDir])`.
- **Success (`200`)**: `{"success": true, "run_id": <int>, "train_rows": <int|null>, "test_rows": <int|null>}`
- **Errors**: `422 "Please upload dataset first"`, `404 "Dataset not found"`, `422 "Target column is required"`, `500 <python message or Throwable message>`.
- **Side effects**: Writes `storage/configs/pipeline_{datasetId}_{time()}.json`; inserts/updates `pipeline_runs` (fires `trg_pipeline_status_audit`); Python writes `storage/uploads/clean/run_{datasetId}_{time()}/*`; sets `$_SESSION['last_run_id'] = $runId` on success.

---

### 6. `public/api/profile_clean.php`

- **Method**: Not checked (called via `POST` from `clean.js:20`). **Auth**: `apiRequireAuth()`. **Timeout**: 300s.
- **Inputs**: None (uses `$_SESSION['last_run_id']`).
- **Validation**: `last_run_id > 0` (`422`); run owned by user, `status='completed'`, `clean_path` non-empty (`404`); `config_json.target_column` non-empty (`422`); `dirname(clean_path)` exists (`404`).
- **Python**: `runPythonScript('process.py', ['profile_clean_splits', $outputDir, $targetColumn, $reportPath])`.
- **Success (`200`)**: `{"success": true, "report_url": "/report.php?f=<url-encoded reportName>"}`.
- **Errors**: `422`, `404`, `500 <python msg or "Profiling failed">`.
- **Side effects**: Writes `storage/reports/clean_profile_{runId}_{time()}.html`; inserts row in `profiles` (`profile_type='clean'`, `run_id=$runId`).

---

### 7. `public/api/pipeline_status.php`

- **Method**: Not checked. **Auth**: `apiRequireAuth()`. **Unused by current frontend JS.**
- **Inputs**: None (uses `$_SESSION['last_run_id']`).
- **Success (`200`)**:
  - No `last_run_id`: `{"success": true, "completed": false}`
  - With `last_run_id`: `{"success": true, "completed": <bool>, "run_id": <int>}`
- **Side effects**: None.

---

### 8. `public/api/history.php`

- **Method**: `GET` enforced (`405` otherwise). **Auth**: `apiRequireAuth()`.
- **Inputs (`$_GET`)**: `page` (int, min 1, default 1), `limit` (int, clamped 1–50, default 10).
- **Success (`200`)**:
  ```json
  {
    "success": true,
    "runs": [
      {"id": 1, "dataset_name": "sales.csv", "status": "completed", "created_at": "2026-...", "summary": "..."}
    ],
    "pagination": {"page": 1, "limit": 10, "total": 1, "pages": 1}
  }
  ```
- **Errors**: `405 "Method not allowed"`.
- **Side effects**: None (note: `summarizePipelineConfig()` mislabels `rfe` as `Standard PSO`; see [`10_FINDINGS_AND_GAPS.md`](10_FINDINGS_AND_GAPS.md)).

---

### 9. `public/api/profile.php`

- **Methods**: `GET`, `POST`, `DELETE` (`405` otherwise). **Auth**: `apiRequireAuth()`.
- **`GET`**: Returns `200 {"success": true, "user": {"id", "username", "email", "phone"}}` (or `404 "User not found"`).
- **`POST`**:
  - Rejects `email` key in `$_POST` with `403 {"success": false, "errors": {"email": "Email cannot be changed"}}`.
  - Inputs: `username`, `phone`, optional `new_password` (`strlen >= 8`) + `current_password` (required & verified if `new_password !== ''`).
  - Validates via `validateProfileFields()`. Errors: `422` (`errors`), `403` (wrong current password), `404` (user missing), `409` (duplicate via `mapDuplicateUserError`), `500` (`"Profile update failed"`).
  - Success (`200`): `{"success": true, "message": "Profile updated", "user": {...}}`.
  - Side effects: Transaction calling `CALL sp_update_user_profile(?, ?, ?)` + optional `UPDATE users SET password_hash = ?`.
- **`DELETE`**: Deletes `users` row (cascades `datasets`, `pipeline_runs`, `profiles`; sets `audit_logs.user_id = NULL`), calls `session_destroy()`, returns `200 {"success": true, "message": "Profile deleted"}`. **Does not delete user's files under `storage/`.**

---

## Non-JSON Controllers (`public/`)

| Script | Auth | Params | Behavior & Side Effects |
|--------|------|--------|-------------------------|
| `public/download.php` | `requireAuth()` | `?type=combined\|separated` (default `combined`) | Looks up `$_SESSION['last_run_id']` owned by `user_id` with `status='completed'`. `separated` streams `separated.zip` as `clean_datasets_{runId}.zip` (`application/zip`); anything else streams `combined.csv` (`text/csv`). Exits with plain text on missing run/file. |
| `public/report.php` | `requireAuth()` | `?f=<filename>` | Calls `basename($_GET['f'] ?? '')`, serves `REPORT_DIR/<f>` with `Content-Type: text/html; charset=utf-8` via `readfile()`. `404 "Report not found"` if empty or missing. **No per-user ownership check.** |
| `public/logout.php` | None | None | Calls `session_destroy()` and `Location: /index.php`. Does not unset `$_SESSION` or expire `PHPSESSID` cookie. |
