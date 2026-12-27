# DataCraft — Frontend

> Verified across all 6 view pages in `public/*.php`, all 5 JS modules in `public/assets/js/`, and `public/assets/css/style.css`.

## Page-to-JS Module Mapping

| Page (`public/`) | Auth Gate | Nav Key | Loaded JS | Primary Role |
|------------------|-----------|---------|-----------|--------------|
| `index.php` | Public (redirects to `dashboard.php` if logged in) | — | `assets/js/auth.js` | Login & registration forms |
| `dashboard.php` | `requireAuth()` | `dashboard` | `assets/js/history.js` | Home card, guide link (`PLATFORM_GUIDE_URL`), paginated history table |
| `raw-data.php` | `requireAuth()` | `raw-data` | `assets/js/upload.js` | Drag-and-drop dataset upload + raw profiling trigger; sets `window.__lastDatasetId` |
| `set-parameters.php` | `requireAuth()` | `set-parameters` | `assets/js/pipeline.js` | 9-step preprocessing wizard |
| `clean-data.php` | `requireAuth()` + `pipelineCompletedForUser()` | `clean-data` | `assets/js/clean.js` | Download Combined / ZIP + clean profiling trigger |
| `profile.php` | `requireAuth()` | `profile` | `assets/js/auth.js` | Readonly profile details, update form, delete account button |

*(Utility pages `download.php`, `report.php`, and `logout.php` render no app UI/JS.)*

---

## `pipeline.js` — State, Navigation, Limits & Payload Contract

### Complete `pipelineState` Shape (`public/assets/js/pipeline.js:14-35`)

| Field | Type | Default | Source DOM Selector(s) |
|-------|------|---------|------------------------|
| `missingValues` | `Record<string,string>` | `{}` | `[data-missing-col]` (`"none"\|"delete"\|"mean"\|"median"\|"mode"\|"flag"`) |
| `caseNormalization` | `Record<string,string>` | `{}` | `[data-case-col]` (`"none"\|"upper"\|"lower"`) |
| `deleteColumns` | `string[]` | `[]` | `[data-delete-col]:checked` |
| `outlierIqr` | `string[]` | `[]` | `[data-outlier="iqr"]:checked` |
| `outlierZscore` | `string[]` | `[]` | `[data-outlier="zscore"]:checked` |
| `outlierWinsor` | `string[]` | `[]` | `[data-outlier="winsor"]:checked` |
| `onehotColumns` | `string[]` | `[]` | `[data-encode="onehot"]:checked` |
| `labelEncodeColumns` | `string[]` | `[]` | `[data-encode="label"]:checked` |
| `minmaxColumns` | `string[]` | `[]` | `[data-scale="minmax"]:checked` |
| `standardColumns` | `string[]` | `[]` | `[data-scale="standard"]:checked` |
| `logTransformColumns` | `string[]` | `[]` | `[data-scale="log"]:checked` |
| `featureSelection.enabled` | `boolean` | `false` | `#featureSelectionEnabled` |
| `featureSelection.method` | `string` | `"hybrid"` | `#featureSelectionMethod` (`"hybrid"\|"standard"\|"rfe"`) |
| `featureSelection.particles` | `number` | `20` | `#featureSelectionParticles` (HTML min 5, max 50) |
| `featureSelection.iterations` | `number` | `30` | `#featureSelectionIterations` (HTML min 5, max 100) |
| `featureSelection.targetCount` | `number` | `10` | `#featureSelectionTargetCount` (dynamic min/max) |
| `featureSelection.rfe_step` | `number` | `1` | `#featureSelectionRfeStep` (dynamic min/max) |
| `featureSelection.rfe_estimator` | `string` | `"rf"` | `#featureSelectionRfeEstimator` (`"rf"\|"linear"`) |
| `targetHandling` | `string` | `"none"` | `#targetHandling` (`"none"\|"log"\|"label"`) |

*(Module-level vars: `datasetColumns = []`, `currentStep = 1`, `configReady = false`, `TOTAL_STEPS = 9`, `DEBUG = false`.)*

### Step Navigation & Dynamic Re-rendering

- `showStep(step)` (`L57-64`) toggles `.hidden` on `.pipeline-step[data-step]` and redraws `#pipelineProgress` dots (`.progress-dot--done`, `.progress-dot--active`).
- Clicking `.step-next` / `.step-back` calls `refreshPipelineState()` → `onStepEnter(target)` → `showStep(target)`.
- Step 2 delete checkbox changes and Step 3 `#targetColumn` changes immediately call `refreshDependentSections()` (`L532-541`), re-rendering Steps 1, 3, 5, 6, 7, 9 and updating Step 8 bounds.
- Clicking `#configureDoneBtn` on Step 9 sets `configReady = true` and reveals `#runPipelineWrap` (`#runPipelineBtn`).
- **No forced auto-redirect** after completion: renders `.pipeline-success-banner` with Run ID, Training rows, Testing rows, and action links (`clean-data.php`, `download.php?type=combined`, `download.php?type=separated`), and calls `showCleanDataNavLink()` (`L594-608`) to inject the Clean Data link into `.nav-links`. *(Old `setTimeout` redirect is commented out at `L699-701`.)*

### `usableFeatureCount()` & `updateFeatureSelectionLimits()` (`L154-161, 297-339`)

- `availableColumns()` = `datasetColumns` minus `pipelineState.deleteColumns`.
- `usableFeatureColumns()` = `availableColumns()` minus `#targetColumn.value`.
- `usableFeatureCount()` = `usableFeatureColumns().length`.
- `updateFeatureSelectionLimits()` sets `min`/`max` on `#featureSelectionTargetCount` and `#featureSelectionRfeStep` to `[maxFeatures > 0 ? 1 : 0, maxFeatures]`, clamps out-of-range numeric values into state, updates `#targetCountHint` and `#rfeStepHint`, and invokes `validateFeatureSelectionInputs()` (which uses `setCustomValidity()` and toggles `#featureSelectionValidationError`).
- **Caveat 1**: Limit is computed *before* One-Hot Encoding, so post-encoding feature space may be wider than `maxFeatures`.
- **Caveat 2**: `submit` handler (`L647`) does not explicitly call `reportValidity()` or abort on `#featureSelectionValidationError` (relies on browser native constraint blocking on visible inputs only).

### Exact FormData Payload Sent to `POST api/process_pipeline.php` (`buildFormPayload`, `L569-592`)

Base fields pulled from `new FormData(pipelineForm)` (native inputs), then overwritten via `fd.set(...)`:

| FormData Key | Format / Value | Notes |
|--------------|----------------|-------|
| `remove_duplicates` | `"1"` or `"0"` | Explicitly set from `#removeDuplicates.checked` |
| `target_column` | string | From `<select id="targetColumn" name="target_column">` |
| `train_percent` | numeric string (`"50"`–`"95"`) | From `<input type="range" id="trainPercent" name="train_percent">` |
| `missing_values` | JSON object string | `JSON.stringify(pipelineState.missingValues)` |
| `case_normalization` | JSON object string | `JSON.stringify(pipelineState.caseNormalization)` |
| `delete_columns` | JSON array string | `JSON.stringify(pipelineState.deleteColumns)` |
| `outlier_iqr` | JSON array string | `JSON.stringify(pipelineState.outlierIqr)` |
| `outlier_zscore` | JSON array string | `JSON.stringify(pipelineState.outlierZscore)` |
| `outlier_winsor` | JSON array string | `JSON.stringify(pipelineState.outlierWinsor)` |
| `onehot_columns` | JSON array string | `JSON.stringify(pipelineState.onehotColumns)` |
| `label_encode_columns` | JSON array string | `JSON.stringify(pipelineState.labelEncodeColumns)` |
| `minmax_columns` | JSON array string | `JSON.stringify(pipelineState.minmaxColumns)` |
| `standard_columns` | JSON array string | `JSON.stringify(pipelineState.standardColumns)` |
| `log_transform_columns` | JSON array string | `JSON.stringify(pipelineState.logTransformColumns)` |
| `feature_selection` | JSON object string | `JSON.stringify(pipelineState.featureSelection)` (snake_case key here vs camelCase `featureSelection` in PHP config!) |
| `target_handling` | `"none"\|"log"\|"label"` | `pipelineState.targetHandling` |

> **Note**: When `missingValues` or `caseNormalization` has entries for a column subsequently deleted in Step 2, those stale keys remain in `pipelineState` and are still serialized (Python safely skips absent columns). Also `pipeline.js` interpolates column names directly into `innerHTML` without HTML escaping — see [`10_FINDINGS_AND_GAPS.md`](10_FINDINGS_AND_GAPS.md).

---

## Other Frontend Modules

| Module | API Calls | Validation & Guards | Expected DOM IDs |
|--------|-----------|---------------------|------------------|
| `auth.js` (68 LOC) | `POST api/auth.php?action=login`, `POST api/auth.php?action=register`, `POST api/profile.php`, `DELETE api/profile.php` | Relies on HTML5 (`required`, `minlength`, `type="email"`), server JSON `errors` joined by `formatFieldErrors()`, native `confirm("Delete profile permanently?")` | `#loginForm`, `#registerForm`, `#msg`, `#profileForm`, `#profileMsg`, `#displayName`, `#displayPhone`, `#deleteProfileBtn` |
| `upload.js` (159 LOC) | `POST api/upload.php`, `POST api/profile_raw.php` | Client extension allowlist `["csv","json","xls","xlsx","txt","parquet"]`; drag-depth counter; pre-opens `about:blank` tab to avoid popup blockers; falls back if JSON parse fails | `#dropZone`, `#datasetInput`, `#selectedFileName`, `#uploadSubmitBtn`, `#uploadForm`, `#uploadMsg`, `#rawVizBtn`, `window.__lastDatasetId` |
| `clean.js` (51 LOC) | `GET download.php?type=combined`, `GET download.php?type=separated`, `POST api/profile_clean.php` (`credentials: "same-origin"`) | Pre-opens `about:blank` tab; closes tab on error/non-JSON | `#downloadCombinedBtn`, `#downloadSeparatedBtn`, `#cleanVizBtn`, `#cleanMsg` |
| `history.js` (73 LOC) | `GET api/history.php?page={page}&limit=10` | Escapes all dynamic text via `escapeHtml()` (safe against XSS); hides pagination if `pages <= 1` | `#historyMsg`, `#historyTable`, `#historyBody`, `#historyPagination`, `#historyPrev`, `#historyNext`, `#historyPageInfo` |

---

## Hardcoded Strings, URLs & Branding Occurrences

| File:Line | Value | Notes |
|-----------|-------|-------|
| `public/assets/css/style.css:1` | `/* Data Preprocessing Platform — UI only */` | Legacy comment |
| `public/assets/css/style.css:53` | `content: "Data Craft";` | Two-word CSS-injected top banner (uppercased via CSS) |
| `public/index.php:13` | `<title>Login - Data Preprocessing Platform</title>` | Legacy `<title>` |
| `public/index.php:18` | `<h1>Data Preprocessing Platform</h1>` | Legacy heading |
| `public/dashboard.php:13` | `<title>Dashboard</title>` | No product name suffix |
| `public/raw-data.php:13` | `<title>Raw Data</title>` | No product name suffix |
| `public/set-parameters.php:13` | `<title>Set Parameters</title>` | No product name suffix |
| `public/clean-data.php:17` | `<title>Clean Data</title>` | No product name suffix |
| `public/profile.php:14` | `<title>Profile</title>` | No product name suffix |
| `public/dashboard.php:23` | `<?= htmlspecialchars(PLATFORM_GUIDE_URL) ?>` | External Google Drive URL defined in `app/config/config.php:18` |
| `public/assets/js/pipeline.js:688-690` | `clean-data.php`, `download.php?type=combined`, `download.php?type=separated` | Relative links (ignore `BASE_URL`) |
| `public/assets/js/*.js` | `api/*.php`, `dashboard.php`, `index.php`, `download.php` | All JS URLs are relative to `public/` (do not respect non-empty `BASE_URL`) |
| `app/lib/nav.php:24-44` | `dashboard.php`, `raw-data.php`, `set-parameters.php`, `clean-data.php`, `profile.php`, `logout.php` | Relative nav hrefs (do not prepend `BASE_URL`) |
