# DataCraft — Database Schema

> Verified from `database/schema.sql` (129 LOC), `database/migrations/001_profile_and_updates.sql` (17 LOC), `database/seed.sql` (111 LOC), and `database/queries.sql` (72 LOC).

## Database Configuration & Execution Order

- **Default DB name**: `dms_preprocessing` (`database/schema.sql:1-3`, `app/config/db.php:15`).
- **Connection charset**: `utf8mb4` (`app/config/db.php:19`).
- **Engine**: Default MySQL 8 engine (InnoDB assumed for FK/transaction support; not explicitly specified in DDL — `UNVERIFIED` on non-default servers).
- **Mandatory SQL execution order**:
  1. `database/schema.sql` *(WARNING: begins with `DROP DATABASE IF EXISTS dms_preprocessing;` — destructive!)*
  2. `database/seed.sql` *(Optional — inserts 20 synthetic rows per table; incompatible with live UI config format and non-functional hashes)*
  3. `database/migrations/001_profile_and_updates.sql` *(Required — replaces 4-arg `sp_update_user_profile` with the 3-arg version called by `public/api/profile.php:57`)*

> Do **not** run `database/queries.sql` as part of setup; it executes an `INSERT INTO datasets` demo statement (`L50-51`), a `START TRANSACTION` insert (`L59-63`), and an outdated 4-argument `CALL sp_update_user_profile(...)` (`L55`).

---

## ER Diagram

```mermaid
erDiagram
    users ||--o{ datasets : "user_id (ON DELETE CASCADE)"
    users ||--o{ pipeline_runs : "user_id (ON DELETE CASCADE)"
    users ||--o{ audit_logs : "user_id (ON DELETE SET NULL)"
    datasets ||--o{ pipeline_runs : "dataset_id (ON DELETE CASCADE)"
    datasets ||--o{ profiles : "dataset_id (ON DELETE CASCADE)"
    pipeline_runs ||--o{ profiles : "run_id (ON DELETE SET NULL)"

    users {
        INT id PK "AUTO_INCREMENT"
        VARCHAR_50 username UK "NOT NULL, CHECK >= 3 chars"
        VARCHAR_100 email UK "NOT NULL, CHECK LIKE '%@%'"
        VARCHAR_20 phone UK "NOT NULL"
        VARCHAR_255 password_hash "NOT NULL (bcrypt)"
        TIMESTAMP created_at "DEFAULT CURRENT_TIMESTAMP"
    }

    datasets {
        INT id PK "AUTO_INCREMENT"
        INT user_id FK "NOT NULL"
        VARCHAR_255 original_name "NOT NULL"
        VARCHAR_255 stored_name UK "NOT NULL"
        VARCHAR_20 file_type "NOT NULL, CHECK IN 6 types"
        TEXT raw_path "NOT NULL"
        TIMESTAMP uploaded_at "DEFAULT CURRENT_TIMESTAMP"
    }

    pipeline_runs {
        INT id PK "AUTO_INCREMENT"
        INT dataset_id FK "NOT NULL"
        INT user_id FK "NOT NULL"
        JSON config_json "NOT NULL"
        VARCHAR_20 status "NOT NULL DEFAULT 'running'"
        TEXT clean_path "NULL"
        TIMESTAMP created_at "DEFAULT CURRENT_TIMESTAMP"
        TIMESTAMP updated_at "ON UPDATE CURRENT_TIMESTAMP"
    }

    profiles {
        INT id PK "AUTO_INCREMENT"
        INT dataset_id FK "NOT NULL"
        INT run_id FK "NULL"
        VARCHAR_20 profile_type "NOT NULL, CHECK raw|clean"
        TEXT report_path "NOT NULL"
        TIMESTAMP generated_at "DEFAULT CURRENT_TIMESTAMP"
    }

    audit_logs {
        INT id PK "AUTO_INCREMENT"
        INT user_id FK "NULL"
        VARCHAR_50 entity "NOT NULL"
        INT entity_id "NOT NULL"
        VARCHAR_50 action "NOT NULL"
        VARCHAR_255 message "NOT NULL"
        TIMESTAMP created_at "DEFAULT CURRENT_TIMESTAMP"
    }
```

---

## Tables, Columns, Constraints & Indexes

> No explicit secondary `CREATE INDEX` statements exist; indexes come solely from `PRIMARY KEY`, `UNIQUE`, and `FOREIGN KEY` constraints.

### `users` (`database/schema.sql:5-14`)

| Column | Type | Null | Default / Extra | Constraints / Indexes |
|--------|------|------|-----------------|-----------------------|
| `id` | `INT` | NO | `AUTO_INCREMENT` | `PRIMARY KEY` |
| `username` | `VARCHAR(50)` | NO | — | `UNIQUE`, `CHECK (CHAR_LENGTH(username) >= 3)` |
| `email` | `VARCHAR(100)` | NO | — | `UNIQUE`, `CHECK (email LIKE '%@%')` |
| `phone` | `VARCHAR(20)` | NO | — | `UNIQUE` |
| `password_hash` | `VARCHAR(255)` | NO | — | — |
| `created_at` | `TIMESTAMP` | YES | `CURRENT_TIMESTAMP` | — |

### `datasets` (`database/schema.sql:16-26`)

| Column | Type | Null | Default / Extra | Constraints / Indexes |
|--------|------|------|-----------------|-----------------------|
| `id` | `INT` | NO | `AUTO_INCREMENT` | `PRIMARY KEY` |
| `user_id` | `INT` | NO | — | `FK → users(id) ON DELETE CASCADE` |
| `original_name` | `VARCHAR(255)` | NO | — | — |
| `stored_name` | `VARCHAR(255)` | NO | — | `UNIQUE` |
| `file_type` | `VARCHAR(20)` | NO | — | `CHECK (file_type IN ('csv', 'json', 'xls', 'xlsx', 'txt', 'parquet'))` |
| `raw_path` | `TEXT` | NO | — | — |
| `uploaded_at` | `TIMESTAMP` | YES | `CURRENT_TIMESTAMP` | — |

### `pipeline_runs` (`database/schema.sql:28-39`)

| Column | Type | Null | Default / Extra | Constraints / Indexes |
|--------|------|------|-----------------|-----------------------|
| `id` | `INT` | NO | `AUTO_INCREMENT` | `PRIMARY KEY` |
| `dataset_id` | `INT` | NO | — | `FK → datasets(id) ON DELETE CASCADE` |
| `user_id` | `INT` | NO | — | `FK → users(id) ON DELETE CASCADE` |
| `config_json` | `JSON` | NO | — | — |
| `status` | `VARCHAR(20)` | NO | `'running'` | `CHECK (status IN ('running', 'completed', 'failed'))` |
| `clean_path` | `TEXT` | YES | `NULL` | — |
| `created_at` | `TIMESTAMP` | YES | `CURRENT_TIMESTAMP` | — |
| `updated_at` | `TIMESTAMP` | YES | `CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP` | — |

### `profiles` (`database/schema.sql:41-51`)

| Column | Type | Null | Default / Extra | Constraints / Indexes |
|--------|------|------|-----------------|-----------------------|
| `id` | `INT` | NO | `AUTO_INCREMENT` | `PRIMARY KEY` |
| `dataset_id` | `INT` | NO | — | `FK → datasets(id) ON DELETE CASCADE` |
| `run_id` | `INT` | YES | `NULL` | `FK → pipeline_runs(id) ON DELETE SET NULL` |
| `profile_type` | `VARCHAR(20)` | NO | — | `CHECK (profile_type IN ('raw', 'clean'))` |
| `report_path` | `TEXT` | NO | — | — |
| `generated_at` | `TIMESTAMP` | YES | `CURRENT_TIMESTAMP` | — |

### `audit_logs` (`database/schema.sql:53-62`)

| Column | Type | Null | Default / Extra | Constraints / Indexes |
|--------|------|------|-----------------|-----------------------|
| `id` | `INT` | NO | `AUTO_INCREMENT` | `PRIMARY KEY` |
| `user_id` | `INT` | YES | `NULL` | `FK → users(id) ON DELETE SET NULL` |
| `entity` | `VARCHAR(50)` | NO | — | — |
| `entity_id` | `INT` | NO | — | — |
| `action` | `VARCHAR(50)` | NO | — | — |
| `message` | `VARCHAR(255)` | NO | — | Risk: `trg_dataset_audit` concatenates `18 + original_name(255) = 273` chars |
| `created_at` | `TIMESTAMP` | YES | `CURRENT_TIMESTAMP` | — |

---

## Triggers, Stored Procedures & Views

### Triggers

| Name | Event / Timing | Table | Logic | Caveats |
|------|----------------|-------|-------|---------|
| `trg_users_phone_format` (`schema.sql:65-70`) | `BEFORE INSERT` | `users` | `REPLACE(REPLACE(REPLACE(NEW.phone, ' ', ''), '-', ''), '(', '')` | **Bug**: does NOT strip `)`! Also does not run on `UPDATE`. |
| `trg_dataset_audit` (`schema.sql:72-78`) | `AFTER INSERT` | `datasets` | Inserts `audit_logs` row with `entity='dataset'`, `action='insert'`, `message=CONCAT('Dataset uploaded: ', NEW.original_name)` | Can overflow `VARCHAR(255)` in strict SQL mode if `original_name` > 237 chars. |
| `trg_pipeline_status_audit` (`schema.sql:80-88`) | `AFTER UPDATE` | `pipeline_runs` | When `OLD.status <> NEW.status`, inserts `audit_logs` row with `entity='pipeline_run'`, `action='status_update'`, `message=CONCAT('Pipeline status changed to ', NEW.status)` | Never read by app UI/API. |

### Stored Procedures

| Name & Signature | Source | Logic | Called By App? |
|------------------|--------|-------|----------------|
| `sp_update_user_profile(IN p_user_id INT, IN p_username VARCHAR(50), IN p_email VARCHAR(100), IN p_phone VARCHAR(20))` | `schema.sql:90-99` *(dropped by Migration 001)* | Updates `username`, `email`, `phone` where `id = p_user_id` | Replaced by 001 |
| `sp_update_user_profile(IN p_user_id INT, IN p_username VARCHAR(50), IN p_phone VARCHAR(20))` | `migrations/001_profile_and_updates.sql:7-16` | Updates `username`, `phone` only (email immutable) where `id = p_user_id` | **YES** (`public/api/profile.php:57`) |
| `sp_dataset_summary(IN p_user_id INT)` | `schema.sql:101-114` | Returns `user_id`, `username`, `total_datasets`, `total_runs`, `completed_runs` via `LEFT JOIN`s | **NO** (only `queries.sql:56`) |

> **Subtle bug in `sp_dataset_summary` & `vw_user_dataset_stats`**: Joining `users` to both `datasets` and `pipeline_runs` creates a Cartesian multiplication for `SUM(pr.status = 'completed')` when a user has multiple datasets and multiple runs (`COUNT(DISTINCT ...)` protects counts, `SUM(...)` is inflated).

### Views

| Name | Source | Columns & Logic | Called By App? |
|------|--------|-----------------|----------------|
| `vw_user_dataset_stats` | `schema.sql:118-129` | `user_id`, `username`, `datasets_uploaded` (`COUNT(DISTINCT d.id)`), `pipeline_runs` (`COUNT(DISTINCT pr.id)`), `latest_upload` (`MAX(d.uploaded_at)`) grouped by user | **NO** (only `queries.sql:46`) |

---

## Seed Data (`database/seed.sql`) — Structural Summary

All credential/hash values are intentionally omitted/redacted.

| Table | Rows Inserted | Structural Notes |
|-------|--------------:|------------------|
| `users` | 20 | Sequential synthetic users (`user01`–`user20`), fake email domain, sequential 11-digit phone strings, **invalid/placeholder bcrypt hash strings** (too short to be valid hashes; logins against seeded users will always fail `password_verify()`). |
| `datasets` | 20 | One dataset per user (`sales_01`–`sales_20`), covering `csv` (16), `json` (1), `txt` (1), `xlsx` (1), `parquet` (1); relative `raw_path` strings pointing to non-existent files under `storage/uploads/raw/`. |
| `pipeline_runs` | 20 | Mix of `completed` (15), `failed` (3), `running` (2). Uses **legacy `config_json` keys** (`missing_action`, `outlier_action`, `outlier_detection`, `encoding_method`, `scaling_method`, `skip_outliers`, `skip_scaling`, `skip_feature_selection`) — none of which `summarizePipelineConfig()` or `process.py` recognize! |
| `profiles` | 20 | 10 `raw` (`run_id=NULL`, datasets 1–10) and 10 `clean` (`run_id` 11–20, datasets 11–20); non-existent HTML paths. |
| `audit_logs` | 20 | 6 dataset `insert` rows + 14 pipeline `status_update` rows (note: inserts into `datasets` and `pipeline_runs` above also fire `trg_dataset_audit`, creating 20 extra trigger-generated rows — 40 total `audit_logs` rows after seeding). |
