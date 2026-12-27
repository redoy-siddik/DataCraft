# DataCraft API Reference (Phase 2)

Localhost-only REST API (`http://127.0.0.1:8765`). All payloads and fields use
`snake_case`. Errors return `{"error": {"code": "...", "message": "...", "fields?": [...]}}`.

Mutating requests (`POST`, `PUT`, `PATCH`, `DELETE`) except `/api/health` require
the double-submit CSRF cookie (`datacraft_csrf`) + matching `X-CSRF-Token` header.
Authenticated routes validate the signed `datacraft_session` HttpOnly cookie
against `users.session_id`. Cross-user resource access always returns `404`.

| Method | Path | Auth | CSRF | Status | Purpose |
|--------|------|------|------|--------|---------|
| GET | `/api/health` | No | Exempt | 200 | Service health and version (`{status, version}`) |
| POST | `/api/auth/register` | No | Yes | 201 / 409 / 422 | Register account (`username>=3`, `password>=8`), start session |
| POST | `/api/auth/login` | No | Yes | 200 / 401 | Authenticate and rotate `session_id` |
| POST | `/api/auth/logout` | Yes | Yes | 200 | Clear DB `session_id` and session cookie |
| GET | `/api/auth/me` | Yes | No | 200 / 401 | Return current user profile |
| POST | `/api/auth/password` | Yes | Yes | 200 / 401 / 422 | Change password, rotate `session_id`, refresh cookie |
| DELETE | `/api/auth/me` | Yes | Yes | 200 | Cascade-delete account, all owned files, and cookies |
| POST | `/api/datasets` | Yes | Yes | 201 / 413 / 422 | Stream-upload `csv`/`json`/`xlsx`/`txt`/`parquet` (size cap env `DATACRAFT_MAX_UPLOAD_MB`, default 200 MB) |
| GET | `/api/datasets` | Yes | No | 200 | List owned datasets |
| GET | `/api/datasets/{id}` | Yes | No | 200 / 404 | Dataset metadata |
| GET | `/api/datasets/{id}/info` | Yes | No | 200 / 404 / 422 | Column types (`numerical`/`categorical`), missing, `nunique`, `row_count`, `has_missing` |
| POST | `/api/datasets/{id}/profile` | Yes | Yes | 202 / 404 | Enqueue raw profiling job (`{job_id}`) |
| DELETE | `/api/datasets/{id}` | Yes | Yes | 200 / 404 | Cascade-delete dataset, raw file, run dirs, and reports |
| POST | `/api/runs` | Yes | Yes | 202 / 404 / 422 | Validate `PipelineConfig`, enqueue pipeline job (`{run_id, job_id}`) |
| GET | `/api/runs?page=&limit=` | Yes | No | 200 | Paginated owned run history with human-readable summary |
| GET | `/api/runs/{id}` | Yes | No | 200 / 404 | Full run details (config, manifest, warnings, feature_selection, timestamps, error) |
| DELETE | `/api/runs/{id}` | Yes | Yes | 200 / 404 | Delete run and remove its output directory |
| GET | `/api/runs/{id}/download?artifact=` | Yes | No | 200 / 404 / 409 / 422 | Download `combined`, `separated`, `X_train`, `X_test`, `y_train`, or `y_test` |
| POST | `/api/runs/{id}/profile` | Yes | Yes | 202 / 404 / 409 | Enqueue clean-split profiling job for completed run |
| GET | `/api/jobs/{id}` | Yes | No | 200 / 404 | Poll background job status, result, error, timestamps |
| GET | `/api/reports?dataset_id=&run_id=` | Yes | No | 200 | List owned HTML profiling reports |
| GET | `/api/reports/{id}` | Yes | No | 200 / 404 | Serve HTML report with `Content-Security-Policy: sandbox allow-scripts allow-popups` and `X-Content-Type-Options: nosniff` |
