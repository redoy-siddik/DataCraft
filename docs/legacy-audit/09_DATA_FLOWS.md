# DataCraft — Data Flows

> End-to-end Mermaid sequence diagrams for all 8 core workflows. Every persistence touchpoint (MySQL tables, triggers, PHP session keys, and `storage/` files) is explicitly marked.

## 1. Register & Login

```mermaid
sequenceDiagram
    actor U as Browser (auth.js)
    participant API as public/api/auth.php
    participant DB as MySQL (users)
    participant S as PHP Session

    U->>API: POST ?action=register (username, email, phone, password)
    API->>API: validateRegistrationFields() + PASSWORD_BCRYPT
    API->>DB: INSERT INTO users
    Note over DB: Trigger trg_users_phone_format (strips space, '-', '(' only)
    DB-->>API: OK or 23000 duplicate
    API-->>U: 200 {success, message} | 422/409 {errors}

    U->>API: POST ?action=login (email, password)
    API->>DB: SELECT id, password_hash FROM users WHERE email=?
    API->>API: password_verify()
    API->>S: $_SESSION['user_id'] = id (no regenerate_id)
    API-->>U: 200 {success: true} -> redirect dashboard.php
```

## 2. Raw Dataset Upload

```mermaid
sequenceDiagram
    actor U as Browser (upload.js)
    participant API as public/api/upload.php
    participant FS as storage/uploads/raw/
    participant DB as MySQL (datasets)
    participant S as PHP Session

    U->>API: POST multipart (dataset)
    API->>API: apiRequireAuth() + ensureDirectories() + extension check
    API->>FS: move_uploaded_file -> raw_{uniqid}_{sanitized}
    API->>DB: INSERT INTO datasets (user_id, original_name, stored_name, file_type, raw_path)
    Note over DB: Trigger trg_dataset_audit -> INSERT audit_logs
    alt PDOException
        API->>FS: unlink(targetPath)
        API-->>U: 500 apiDatabaseErrorMessage()
    else Success
        API->>S: $_SESSION['last_dataset_id'] = datasetId
        API-->>U: 200 {success: true, dataset_id}
    end
```

## 3. Raw Data Profiling

```mermaid
sequenceDiagram
    actor U as Browser (upload.js)
    participant API as public/api/profile_raw.php
    participant DB as MySQL (datasets, profiles)
    participant Py as process.py profile_raw
    participant FS as storage/reports/
    participant R as public/report.php

    U->>U: window.open("about:blank")
    U->>API: POST (dataset_id)
    API->>DB: SELECT * FROM datasets WHERE id=? AND user_id=?
    API->>Py: exec() profile_raw <raw_path> <report_path>
    Py->>FS: Read raw file; write raw_profile_{datasetId}_{ts}.html
    Py-->>API: stdout/stderr merged JSON {success:true, report_path}
    API->>DB: INSERT INTO profiles (profile_type='raw', run_id=NULL)
    API-->>U: 200 {success: true, report_url: "/report.php?f=..."}
    U->>R: GET /report.php?f=raw_profile_...html
    R->>FS: readfile(REPORT_DIR/<basename>)
    R-->>U: text/html (no ownership check!)
```

## 4. `dataset_info` (Wizard Bootstrap)

```mermaid
sequenceDiagram
    actor U as Browser (pipeline.js)
    participant API as public/api/dataset_info.php
    participant S as PHP Session
    participant DB as MySQL (datasets)
    participant Py as process.py dataset_info
    participant FS as storage/uploads/raw/

    U->>API: GET api/dataset_info.php
    API->>S: Read last_dataset_id & user_id
    API->>DB: SELECT * FROM datasets WHERE id=? AND user_id=?
    API->>Py: exec() dataset_info <raw_path>
    Py->>FS: read_dataset(raw_path)
    Py-->>API: JSON {columns, has_missing, row_count}
    API-->>U: 200 {success, dataset_id, columns, has_missing, row_count}
    U->>U: Populate datasetColumns, render Step 1..9 controls
```

## 5. Full Pipeline Run

```mermaid
sequenceDiagram
    actor U as Browser (pipeline.js)
    participant API as public/api/process_pipeline.php
    participant FS as storage/ (configs & uploads/clean)
    participant DB as MySQL (pipeline_runs, audit_logs)
    participant Py as process.py run_pipeline
    participant S as PHP Session

    U->>API: POST FormData (16 fields, JSON strings)
    API->>S: Read last_dataset_id & user_id
    API->>DB: SELECT * FROM datasets WHERE id=? AND user_id=?
    API->>FS: Write configs/pipeline_{datasetId}_{ts}.json
    API->>DB: BEGIN + INSERT pipeline_runs (status='running')
    API->>Py: exec() run_pipeline <raw> <config> <run_{id}_{ts}/>
    Py->>FS: Read raw + config; run Stages 1-9 (split at 4)
    Py->>FS: Write X_train, X_test, y_train, y_test, combined.csv, separated.zip
    Py-->>API: JSON {success, train_rows, test_rows, feature_selection}
    alt Success
        API->>DB: UPDATE status='completed', clean_path=combined.csv + COMMIT
        Note over DB: Trigger trg_pipeline_status_audit -> INSERT audit_logs
        API->>S: $_SESSION['last_run_id'] = runId
        API-->>U: 200 {success, run_id, train_rows, test_rows}
        U->>U: Render summary banner + inject Clean Data nav link
    else Failure
        API->>DB: UPDATE status='failed' + COMMIT
        Note over DB: Trigger trg_pipeline_status_audit -> INSERT audit_logs
        API-->>U: 500 {success: false, message}
    end
```

## 6. Clean Data Profiling (Split Merge)

```mermaid
sequenceDiagram
    actor U as Browser (clean.js)
    participant API as public/api/profile_clean.php
    participant S as PHP Session
    participant DB as MySQL (pipeline_runs, profiles)
    participant Py as process.py profile_clean_splits
    participant FS as storage/ (clean & reports)

    U->>U: window.open("about:blank")
    U->>API: POST api/profile_clean.php (same-origin cookie)
    API->>S: Read last_run_id & user_id
    API->>DB: SELECT pr.*, d.id FROM pipeline_runs JOIN datasets (status='completed')
    API->>API: Parse config_json.target_column
    API->>Py: exec() profile_clean_splits <outputDir> <target_column> <reportPath>
    Py->>FS: Read X_train, X_test, y_train, y_test (ignores combined.csv/_split)
    Py->>Py: Attach target_column, concat train+test, build ProfileReport
    Py->>FS: Write reports/clean_profile_{runId}_{ts}.html
    Py-->>API: JSON {success: true, report_path}
    API->>DB: INSERT INTO profiles (profile_type='clean', run_id=last_run_id)
    API-->>U: 200 {success: true, report_url}
```

## 7. Run History

```mermaid
sequenceDiagram
    actor U as Browser (history.js)
    participant API as public/api/history.php
    participant S as PHP Session
    participant DB as MySQL (pipeline_runs, datasets)

    U->>API: GET api/history.php?page=1&limit=10
    API->>S: Read user_id
    API->>DB: SELECT COUNT(*) FROM pipeline_runs WHERE user_id=?
    API->>DB: SELECT pr.id, status, created_at, config_json, d.original_name ... LIMIT ? OFFSET ?
    API->>API: summarizePipelineConfig(config) for each row (mislabels 'rfe'!)
    API-->>U: 200 {success, runs[], pagination{page,limit,total,pages}}
    U->>U: Render table rows with escapeHtml()
```

## 8. Downloads

```mermaid
sequenceDiagram
    actor U as Browser (clean.js / banner)
    participant DL as public/download.php
    participant S as PHP Session
    participant DB as MySQL (pipeline_runs)
    participant FS as storage/uploads/clean/

    U->>DL: GET download.php?type=combined|separated
    DL->>S: Read user_id & last_run_id
    DL->>DB: SELECT clean_path, status FROM pipeline_runs WHERE id=? AND user_id=?
    alt type === 'separated'
        DL->>FS: readfile(dirname(clean_path)/separated.zip)
        DL-->>U: application/zip (clean_datasets_{runId}.zip)
    else default / combined
        DL->>FS: readfile(clean_path)
        DL-->>U: text/csv (combined.csv)
    end
```
