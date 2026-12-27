# DataCraft — Python Processing Engine

> Verified from `python/process.py` (575 LOC) and `python/requirements.txt` (8 LOC).

## CLI Commands & `argv` Contract

Entrypoint: `python/process.py:540-575` (`main()`). Always sets `TQDM_DISABLE=1` (`L7`) via `os.environ.setdefault` before importing scientific libraries.

| Command (`sys.argv[1]`) | Positional Arguments | Output JSON on `stdout` (`ok(...)`) | Called By |
|-------------------------|----------------------|-------------------------------------|-----------|
| `profile_raw` | `<raw_path> <report_path>` | `{"success": true, "report_path": "..."}` | `public/api/profile_raw.php:27` |
| `profile_clean` | `<clean_path> <report_path>` | `{"success": true, "report_path": "..."}` | **Unused (dead command)** |
| `profile_clean_splits` | `<output_dir> <target_column> <report_path>` | `{"success": true, "report_path": "..."}` | `public/api/profile_clean.php:38` |
| `dataset_info` | `<raw_path>` | `{"success": true, "columns": [...], "has_missing": bool, "row_count": int}` | `public/api/dataset_info.php:21` |
| `run_pipeline` | `<raw_path> <config_path> <output_dir>` | `{"success": true, "output_dir", "combined_path", "zip_path", "train_rows", "test_rows", "feature_selection"}` | `public/api/process_pipeline.php:111` |

On error: `fail(msg)` prints `{"success": false, "message": str(msg)}` and calls `sys.exit(1)` (`L19-21`). Timing logs (`[DEBUG] <cmd> finished in Xs`) are written to `sys.stderr` (`L10-13,549-568`).

---

## Function Inventory (`python/process.py`)

| Function | Signature | Lines | Purpose |
|----------|-----------|------:|---------|
| `log_debug` | `(msg)` | 10–13 | Writes `[DEBUG] {msg}\n` to `sys.stderr` and flushes |
| `ok` | `(**kwargs)` | 16–17 | Prints `{"success": True, **kwargs}` JSON to `stdout` (flushed) |
| `fail` | `(msg)` | 19–21 | Prints `{"success": False, "message": str(msg)}` and exits `1` |
| `read_dataset` | `(path, nrows=None)` | 24–45 | Reads `.csv`, `.json`, `.xls`/`.xlsx`, `.txt` (auto-sep fallback `\t`), `.parquet` |
| `is_numeric_series` | `(s)` | 48–50 | Wraps `pd.api.types.is_numeric_dtype(s)` |
| `ensure_dict` | `(value)` | 53–54 | Returns `value` if `dict` else `{}` |
| `ensure_list` | `(value)` | 57–58 | Returns `value` if `list` else `[]` |
| `profile_to_html` | `(input_path, report_path)` | 61–65 | Runs `ProfileReport(df, title="Dataset Profile", explorative=True).to_file()` |
| `dataset_info` | `(raw_path)` | 68–84 | Returns column name, `numerical`/`categorical`, missing count, `has_missing`, `row_count` |
| `impute_column` | `(df, col, method)` | 87–95 | In-place fill for `mean`, `median`, or `mode` (empty string fallback if mode empty) |
| `merge_clean_splits` | `(output_dir, target_column)` | 98–113 | Reads `X_train`, `X_test`, `y_train`, `y_test` CSVs, attaches target column, concatenates |
| `profile_clean_splits` | `(output_dir, target_column, report_path)` | 116–120 | Calls `merge_clean_splits`, generates `Clean Dataset Profile` HTML report |
| `apply_outlier_iqr` | `(df, cols)` | 123–133 | Filters rows outside `[Q1 - 1.5*IQR, Q3 + 1.5*IQR]` on numeric columns |
| `apply_outlier_zscore` | `(df, cols)` | 136–146 | Keeps rows where `abs(zscore(..., nan_policy="omit")) < 3` across valid numeric cols |
| `apply_winsorization` | `(df, cols)` | 149–156 | Clips numeric columns to `[5th, 95th]` percentiles in place |
| `apply_log_transform` | `(series)` | 159–164 | `np.log1p(series - min_v + 1)` if `min_v <= 0`, else `np.log(series)` |
| `_is_classification_target` | `(y)` | 167–171 | Returns `True` if non-numeric OR numeric with `nunique() <= 20` |
| `_fitness_score` | `(X, y, selected_mask)` | 174–198 | 3-fold CV RF score (`accuracy` or `r2`); returns `-1.0` on empty/NaN/exception |
| `_mutual_info_scores` | `(X, y)` | 201–211 | `mutual_info_classif` / `mutual_info_regression` on `X.fillna(0)` (fallback all ones) |
| `_mask_from_topk` | `(scores, k, n_features)` | 214–219 | Boolean mask selecting top-`k` indices via `np.argsort(scores)[::-1][:k]` |
| `_pso_search` | `(X, y, n_particles, n_iterations, target_k, method)` | 222–268 | Deterministic (`seed=42`) Standard or Hybrid PSO search |
| `_rfe_search` | `(X, y, target_k, step=1, estimator_name="rf")` | 271–312 | `sklearn.feature_selection.RFE` with RF or linear/logistic estimator + fallback |
| `apply_feature_selection` | `(X_train, y_train, X_test, config)` | 315–378 | Normalizes method aliases, clamps params, runs PSO or RFE, builds metadata |
| `apply_pso_feature_selection` | `(X_train, y_train, X_test, config)` | 381–382 | Legacy alias forwarding to `apply_feature_selection` |
| `run_pipeline` | `(raw_path, config_path, output_dir)` | 385–537 | Executes 9-stage pipeline, writes CSVs + ZIP, emits `ok(...)` |
| `main` | `()` | 540–571 | CLI dispatcher with timing logs and top-level exception handler |

---

## Execution Order & Train/Test Boundary (`run_pipeline`)

1. **Stage 1 — Data Quality (`L394-410`)** *(full dataset)*:
   - Missing values loop: `delete` (`dropna`), `flag` (creates `{col}_missing_flag` int 0/1; leaves original NaNs), `mean`/`median`/`mode` (`impute_column`).
   - Deduplication: `df.drop_duplicates()` if `cfg.get("remove_duplicates", True)`.
   - Case normalization: `upper` or `lower` (preserves `NaN`).
2. **Stage 2 — Delete Columns (`L412-414`)** *(full dataset)*: drops columns listed in `delete_columns` that exist in `df`.
3. **Stage 3 — Feature-Target Separation (`L416-420`)** *(full dataset)*: fails if `target_column` missing; extracts `y = df[target].copy()` and `X = df.drop(columns=[target])`.
4. **Stage 4 — Train-Test Split (`L422-426`)** *(boundary)*:

```python
    train_pct = float(cfg.get("train_percent", 80)) / 100.0
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, train_size=train_pct, random_state=42
    )
```
   > **Note**: No `stratify=` parameter is passed (despite `README.md:45` claiming stratified splits).

5. **Stage 5 — Outlier Handling (`L428-438`)** *(`X_train` / `y_train` only)*: runs IQR → Z-Score → Winsorization sequentially; aligns `y_train = y_train.loc[X_train.index]` after IQR and Z-Score row drops. *(Bug: Z-Score drops all rows if any selected column has NaNs or zero variance.)*
6. **Stage 6 — Categorical Encoding (`L440-457`)** *(fit train, transform test)*:
   - **One-Hot**: `pd.get_dummies(..., drop_first=False)` on both train and test, then `X_test = X_test.reindex(columns=X_train.columns, fill_value=0)`.
   - **Label**: `LabelEncoder` fit on `X_train[c].astype(str)`. Unseen test strings mapped to `-1`. *(Dead local dict `encoders[c] = le` never persisted. Missing values become literal string `"nan"`.)*
7. **Stage 7 — Feature Scaling (`L459-468`)** *(fit train, transform test — except Log)*:
   - **MinMax / Standard**: `MinMaxScaler()` / `StandardScaler()` fit on `X_train`, `.transform()` on `X_test`.
   - **Log Transform**: Calls `apply_log_transform(X_train[c])` and `apply_log_transform(X_test[c])` **independently** — **bug / leakage**: `min_v` is computed separately on test!
8. **Stage 8 — Feature Selection (`L470-473`)** *(`X_train`, `y_train` only)*: skipped if `!enabled` or `n_features <= 1`; selects columns from `X_train`, subsets both `X_train[selected_cols]` and `X_test[selected_cols]`. Runs **after** One-Hot encoding (so `X_train.shape[1]` can exceed pre-encoding UI limit).
9. **Stage 9 — Target Handling (`L475-486`)**:
   - `log` (if `is_numeric_series(y_train)`): calls `apply_log_transform` independently on `y_train` and `y_test` (same shift bug).
   - `label`: fits `LabelEncoder` on `y_train.astype(str)`, maps unseen `y_test` strings to `-1`.

---

## Config JSON Schema (Keys Read by `python/process.py`)

| Key | Type | Default | Allowed Values / Notes |
|-----|------|---------|------------------------|
| `missing_values` | `object` | `{}` | `{col: "none"\|"delete"\|"flag"\|"mean"\|"median"\|"mode"}` |
| `remove_duplicates` | `bool` | `true` | `true` / `false` |
| `case_normalization` | `object` | `{}` | `{col: "none"\|"upper"\|"lower"}` |
| `delete_columns` | `string[]` | `[]` | Column names to drop before split |
| `target_column` | `string` | *(required)* | Must exist in `df.columns` after Stage 2 |
| `train_percent` | `number` | `80` | Divided by `100.0` for `train_size` |
| `outlier_iqr` | `string[]` | `[]` | Numeric feature cols |
| `outlier_zscore` | `string[]` | `[]` | Numeric feature cols |
| `outlier_winsor` | `string[]` | `[]` | Numeric feature cols |
| `onehot_columns` | `string[]` | `[]` | Categorical feature cols |
| `label_encode_columns` | `string[]` | `[]` | Categorical feature cols |
| `minmax_columns` | `string[]` | `[]` | Numeric feature cols |
| `standard_columns` | `string[]` | `[]` | Numeric feature cols |
| `log_transform_columns` | `string[]` | `[]` | Numeric feature cols |
| `featureSelection` | `object` | `{}` | `{enabled: bool, method: "hybrid"\|"hybrid_pso"\|"standard"\|"standard_pso"\|"rfe"\|"recursive_feature_elimination", particles: 5..50 (def 20), iterations: 5..100 (def 30), targetCount: int (def 10), rfe_step|step: int (def 1), rfe_estimator|estimator: "rf"\|"linear"\|"logistic"\|"lr" (def "rf")}` |
| `target_handling` | `string` | `"none"` | `"none"` \| `"log"` \| `"label"` |

### Example Config JSON

```json
{
  "missing_values": {"age": "median", "city": "mode"},
  "remove_duplicates": true,
  "case_normalization": {"city": "lower"},
  "delete_columns": ["customer_id"],
  "target_column": "churn",
  "train_percent": 80,
  "outlier_iqr": ["income"],
  "outlier_zscore": [],
  "outlier_winsor": ["age"],
  "onehot_columns": ["city"],
  "label_encode_columns": ["plan"],
  "minmax_columns": ["age"],
  "standard_columns": ["income"],
  "log_transform_columns": [],
  "target_handling": "label",
  "featureSelection": {
    "enabled": true,
    "method": "hybrid",
    "particles": 20,
    "iterations": 30,
    "targetCount": 5,
    "rfe_step": 1,
    "rfe_estimator": "rf"
  }
}
```

---

## Feature Selection Algorithms

### Hybrid PSO & Standard PSO (`python/process.py:222-268`)

```python
    w, c1, c2 = 0.7, 1.5, 1.5

    for _ in range(n_iterations):
        for i in range(n_particles):
            if method == "hybrid" and mi_scores is not None:
                hybrid = positions[i] * 0.6 + (mi_scores / (mi_scores.max() + 1e-9)) * 0.4
                mask = _mask_from_topk(hybrid, target_k, n_features)
            else:
                mask = _mask_from_topk(positions[i], target_k, n_features)
            score = _fitness_score(X, y, mask)
            if score > pbest_scores[i]:
                pbest_scores[i] = score
                pbest_pos[i] = positions[i].copy()
            if score > gbest_score:
                gbest_score = score
                gbest_pos = positions[i].copy()

        r1, r2 = rng.random((2, n_particles, n_features))
        velocities = w * velocities + c1 * r1 * (pbest_pos - positions) + c2 * r2 * (gbest_pos - positions)
        positions = np.clip(positions + velocities, 0, 1)
```

- **Hybrid formula**: `0.6 * position + 0.4 * (MI / (MI.max() + 1e-9))`.
- **Standard PSO**: uses raw `positions[i]` without mutual information.
- **Fitness (`_fitness_score`, `L174-198`)**: 3-fold CV with `RandomForestClassifier(n_estimators=30, random_state=42, n_jobs=-1)` (`accuracy`) when `_is_classification_target(y)` is `True` (non-numeric or `nunique() <= 20`), else `RandomForestRegressor` (`r2`). Returns `-1.0` if any selected column contains `NaN`.
- **Determinism**: `np.random.default_rng(42)`; velocities initialized in `[-0.1, 0.1]`; positions clipped to `[0, 1]`.

### Recursive Feature Elimination (`python/process.py:271-312`)

- Clamps `target_k` and `step` to `[1, n_features]`.
- Estimator choices:
  - Classification: `LogisticRegression(max_iter=500, random_state=42)` for `linear`/`logistic`/`lr`, else `RandomForestClassifier(n_estimators=30, random_state=42, n_jobs=-1)`.
  - Regression: `LinearRegression()` for `linear`/`lr`, else `RandomForestRegressor(n_estimators=30, random_state=42, n_jobs=-1)`.
- Fits on `X.fillna(0)`; scores final mask via `_fitness_score(X, y, mask)`. On failure, logs debug message and falls back to first `target_k` columns with score `-1.0`.

---

## Output Artifacts & Clean Profiling Merge

Written to `storage/uploads/clean/run_{datasetId}_{ts}/` (`python/process.py:488-519`):

| File | Contents / Columns |
|------|--------------------|
| `X_train.csv` | Selected/transformed training features (`index=False`) |
| `X_test.csv` | Selected/transformed test features (`index=False`) |
| `y_train.csv` | Single-column training target (`y_train.to_frame().to_csv(..., index=False)`) |
| `y_test.csv` | Single-column test target (`y_test.to_frame().to_csv(..., index=False)`) |
| `combined.csv` | Concatenation of train + test rows with target column attached and `_split` column (`"train"` or `"test"`) |
| `separated.zip` | Deflate-compressed archive containing `X_train.csv`, `X_test.csv`, `y_train.csv`, `y_test.csv` |

**Clean profiling (`merge_clean_splits`, `L98-113`)**: Reads the 4 individual split CSVs (ignoring `combined.csv`, so `_split` is excluded), appends `y_train.iloc[:, 0]` / `y_test.iloc[:, 0]` under `target_column`, concatenates train + test, and renders `Clean Dataset Profile` HTML.

---

## `python/requirements.txt` & Import Audit

Verbatim contents (`python/requirements.txt:1-8`):

```text
# NumPy + pandas must be ABI-matched. ydata-profiling requires pandas < 3.0.
numpy>=2.0.0,<2.3.0
pandas>=2.2.0,<3.0
scipy>=1.11.0
scikit-learn>=1.3.0
ydata-profiling>=4.6.0,<5
openpyxl>=3.1.0
pyarrow>=14.0.0
```

- **Stdlib imports**: `json`, `os`, `sys`, `time`, `zipfile` (all built-in).
- **Third-party imports**: `pandas`, `numpy`, `scipy.stats.zscore`, `sklearn.*` (`scikit-learn`), `ydata_profiling.ProfileReport`. All covered by `requirements.txt`.
- **Optional/implicit format engines**: `openpyxl` (for `.xlsx`) and `pyarrow` (for `.parquet`) are declared. **Gap**: legacy `.xls` Excel format (`read_dataset` checks `ext in [".xls", ".xlsx"]` at `L36`) requires `xlrd`, which is **not** listed in `requirements.txt`.
