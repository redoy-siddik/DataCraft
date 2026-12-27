# DataCraft — Architecture

> System layers, PHP↔Python IPC bridge, session/auth/access control model, and transactional execution flow as actually implemented.

## Layer Diagram

```mermaid
flowchart TD
    subgraph Browser["Presentation Layer (Browser)"]
        Pages["PHP View Shells<br/>index · dashboard · raw-data · set-parameters · clean-data · profile"]
        JS["Vanilla JS Modules<br/>auth.js · upload.js · pipeline.js · clean.js · history.js"]
        Pages --> JS
    end

    subgraph App["Application Layer (PHP 8.1+)"]
        API["JSON API Endpoints<br/>public/api/*.php (9 scripts)"]
        Direct["Binary / HTML Controllers<br/>download.php · report.php · logout.php"]
        Helpers["app/lib/helpers.php<br/>jsonResponse · auth gates · validators · IPC"]
        AuthNav["app/lib/auth.php & nav.php<br/>bcrypt · session user · Clean Data gate"]
        HistLib["app/lib/history.php<br/>summarizePipelineConfig()"]
        Cfg["app/config/config.php & db.php<br/>constants · session · PDO singleton"]
    end

    subgraph Python["Processing Layer (Python 3.10+)"]
        Engine["python/process.py<br/>CLI dispatcher (5 commands)"]
        Libs["numpy · pandas · scipy · scikit-learn<br/>ydata-profiling · openpyxl · pyarrow"]
        Engine --> Libs
    end

    subgraph Data["Persistence & Storage"]
        MySQL[("MySQL 8: dms_preprocessing<br/>users · datasets · pipeline_runs · profiles · audit_logs")]
        FS["Local Filesystem: storage/<br/>uploads/raw · uploads/clean · reports · configs"]
    end

    JS -->|"fetch() FormData / GET / DELETE"| API
    Pages -->|"HTTP GET"| Direct
    Pages --> AuthNav
    API --> Helpers
    API --> AuthNav
    API --> HistLib
    API --> Cfg
    Direct --> Helpers
    Direct --> Cfg
    Cfg -->|"PDO (mysql, utf8mb4, native prepares)"| MySQL
    Helpers -->|"exec() + 2>&1 / stdout JSON"| Engine
    Engine -->|"Read raw / write splits, zip, HTML"| FS
    API -->|"Write raw uploads & config JSON"| FS
    Direct -->|"readfile()"| FS
```

---

## PHP ↔ Python IPC Mechanics

### Bridge Implementation (`app/lib/helpers.php:50-79`)

```php
function runPythonScript(string $script, array $args): array
{
    @set_time_limit(300);
    @ini_set('max_execution_time', '300');

    $scriptPath = PYTHON_DIR . DIRECTORY_SEPARATOR . $script;
    if (!file_exists($scriptPath)) {
        return ['success' => false, 'message' => "Script not found: {$script}"];
    }

    $parts = [escapeshellcmd(PYTHON_BIN), escapeshellarg($scriptPath)];
    foreach ($args as $arg) {
        $parts[] = escapeshellarg((string)$arg);
    }
    $command = implode(' ', $parts) . ' 2>&1';
    $output = [];
    $exitCode = 0;
    exec($command, $output, $exitCode);
    $raw = trim(implode(PHP_EOL, $output));

    if ($exitCode !== 0) {
        return ['success' => false, 'message' => $raw ?: 'Python execution failed'];
    }

    $decoded = parsePythonJsonLine($raw);
    if (!is_array($decoded)) {
        return ['success' => false, 'message' => "Invalid Python response: {$raw}"];
    }
    return $decoded;
}
```

### JSON Line Parser (`app/lib/helpers.php:161-177`)

```php
function parsePythonJsonLine(string $raw): ?array
{
    $lines = preg_split("/\r\n|\n|\r/", $raw);
    for ($i = count($lines) - 1; $i >= 0; $i--) {
        $line = trim($lines[$i]);
        if ($line === '' || $line[0] !== '{') {
            continue;
        }
        $decoded = json_decode($line, true);
        if (is_array($decoded) && array_key_exists('success', $decoded)) {
            return $decoded;
        }
    }
    $decoded = json_decode($raw, true);
    return is_array($decoded) ? $decoded : null;
}
```

### IPC Behavior Details

| Aspect | Verified Implementation | Source |
|--------|-------------------------|--------|
| **Execution model** | Synchronous blocking `exec()` inside the PHP HTTP request worker | `app/lib/helpers.php:67` |
| **PYTHON_BIN resolution** | Hardcoded Windows absolute path constant pointing to project `.venv\Scripts\python.exe` — no env var fallback, no `PATH` lookup | `app/config/config.php:17` |
| **stdout vs stderr** | Python sets `TQDM_DISABLE=1` (`process.py:7`) and logs `[DEBUG] ...` to `sys.stderr` (`process.py:10-13`). **HOWEVER**, PHP appends `2>&1` (`helpers.php:64`), **merging stderr into stdout**. Reverse line-scanning in `parsePythonJsonLine()` recovers the JSON object because `ok()`/`fail()` print a single JSON line containing `"success"`. | `python/process.py:7-21`, `app/lib/helpers.php:64,161-177` |
| **Timing quirk** | `log_debug("... finished in Xs")` executes **after** `ok()` flushes stdout (`process.py:548-568`), so the `[DEBUG]` line is actually the *last* line in the merged `2>&1` buffer — `parsePythonJsonLine()` skips it because it starts with `[`, not `{`. | `python/process.py:547-568`, `app/lib/helpers.php:166` |
| **Command escaping** | `escapeshellcmd(PYTHON_BIN)` + `escapeshellarg()` on script path and each argument. Safe against classic shell metacharacter injection on POSIX, **but** on Windows `escapeshellarg()` strips/replaces `%`, `!`, `"` with spaces (risking mangled column names in `profile_clean_splits`). | `app/lib/helpers.php:60-64` |
| **Timeouts** | `@set_time_limit(300)` + `@ini_set('max_execution_time', '300')` in `runPythonScript()`, plus non-suppressed calls at top of `process_pipeline.php:3-4`, `profile_raw.php:3-4`, `profile_clean.php:3-4`. **Note**: `exec()` wait time does not count against PHP CPU timer on Linux, and no `proc_open` timeout exists to kill a hung Python subprocess. | `app/lib/helpers.php:52-53` |
| **Error propagation** | Python `fail(msg)` prints `{"success": false, "message": str(msg)}` and calls `sys.exit(1)` (`process.py:19-21`). Because `$exitCode !== 0`, PHP returns the **raw merged stdout+stderr string** (`$raw`) rather than decoding the JSON `message` field! Uncaught exceptions in `main()` hit `except Exception as e: fail(str(e))`. | `app/lib/helpers.php:70-72`, `python/process.py:19-21,570-571` |
| **Missing argv guard** | `main()` only checks `len(sys.argv) < 2`; missing positional args for a command raise `IndexError` caught by `fail(str(e))`. | `python/process.py:542-571` |

---

## Session, Authentication & Access Control

### Session Bootstrap & Keys

`app/config/config.php:4-6` starts PHP's native session automatically whenever `session_status() === PHP_SESSION_NONE`. No custom cookie flags (`HttpOnly`, `SameSite`, `Secure`, `use_strict_mode`) are configured in code.

| Session Key | Type | Set Where | Read Where | Cleared Where |
|-------------|------|-----------|------------|---------------|
| `user_id` | `int` | `app/lib/auth.php:30` (`loginUser`) | Auth gates, all APIs, `nav.php`, `download.php` | `logout.php:3`, `api/profile.php:83` (`session_destroy()`) |
| `last_dataset_id` | `int` | `public/api/upload.php:45` | `raw-data.php:6`, `api/dataset_info.php:8`, `api/process_pipeline.php:11` | Only on session destroy |
| `last_run_id` | `int` | `public/api/process_pipeline.php:122` | `nav.php:8`, `api/pipeline_status.php:9`, `api/profile_clean.php:11`, `download.php:8` | Only on session destroy |

### Auth Gates (`app/lib/helpers.php:14-28`)

- **`requireAuth()`**: Used by page views (`dashboard.php`, `raw-data.php`, `set-parameters.php`, `clean-data.php`, `profile.php`) and `download.php`, `report.php`. Redirects to `BASE_URL . '/index.php'` if `empty($_SESSION['user_id'])`.
- **`apiRequireAuth()`**: Used by every `public/api/*.php` script except `api/auth.php`. Returns HTTP `401` JSON `{"success": false, "message": "Unauthorized"}` if `empty($_SESSION['user_id'])`.
- **`pipelineCompletedForUser()`** (`app/lib/nav.php:6-17`): Checks `$_SESSION['last_run_id']` belongs to `$_SESSION['user_id']` and has `status = 'completed'`. Controls visibility of the **Clean Data** nav link (`nav.php:29-31`) and redirects `clean-data.php:7-10` to `set-parameters.php` when false.

### Password Hashing & Login Flow

- **Registration** (`public/api/auth.php:31`): `password_hash($password, PASSWORD_BCRYPT)` (default cost; PHP default is 10).
- **Login** (`app/lib/auth.php:18-32`): Fetches `id, password_hash` by `email` via prepared statement, checks `password_verify()`, sets `$_SESSION['user_id'] = (int)$user['id']`. **No `session_regenerate_id(true)` call.**
- **Password update** (`public/api/profile.php:48-64`): Verifies `current_password` via `password_verify()`, then writes new `PASSWORD_BCRYPT` hash inside a DB transaction.
- **No CSRF tokens** are generated or checked on any endpoint.

### Access Control in `download.php` vs `report.php`

| Script | Auth Gate | Ownership Check | Path Traversal Protection | Finding |
|--------|-----------|-----------------|---------------------------|---------|
| `public/download.php:6-47` | `requireAuth()` | **YES**: `WHERE id=? AND user_id=?` (`L14-15`) | Uses DB-stored `clean_path` (no user-supplied filename); `basename()` used in `Content-Disposition` | Safe against traversal & IDOR, though locked to `$_SESSION['last_run_id']` only (cannot download older runs). |
| `public/report.php:5-19` | `requireAuth()` | **NO**: never queries `profiles` table! | `basename($_GET['f'] ?? '')` (`L7`) blocks `../` traversal, **but** no `.html` allowlist and no `realpath()` prefix check | **Confirmed IDOR**: any logged-in user who knows/guesses `raw_profile_{id}_{ts}.html` or `clean_profile_{id}_{ts}.html` can read another user's report. Serves HTML inline same-origin with session cookie. |

---

## Transaction Flow in `public/api/process_pipeline.php`

Exact sequence implemented at `public/api/process_pipeline.php:95-135`:

```mermaid
sequenceDiagram
    participant PHP as process_pipeline.php
    participant FS as storage/
    participant DB as MySQL (InnoDB)
    participant Py as python/process.py

    Note over PHP: Validate session, dataset ownership, target_column
    PHP->>FS: file_put_contents(pipeline_{datasetId}_{ts}.json)
    Note over PHP: Outside transaction — orphaned if DB fails
    PHP->>DB: beginTransaction()
    PHP->>DB: INSERT pipeline_runs (status='running')
    Note over DB: Row inserted; transaction held OPEN during Python run!
    PHP->>Py: runPythonScript('process.py', ['run_pipeline', raw, config, outDir])
    alt Python returns success=false / non-zero exit
        PHP->>DB: UPDATE pipeline_runs SET status='failed' WHERE id=?
        Note over DB: trg_pipeline_status_audit inserts audit_logs row
        PHP->>DB: commit()
        PHP-->>PHP: jsonResponse(500, {success:false, message})
    else Python returns success=true
        PHP->>DB: UPDATE pipeline_runs SET status='completed', clean_path=combined.csv
        Note over DB: trg_pipeline_status_audit inserts audit_logs row
        PHP->>DB: commit()
        Note over PHP: $_SESSION['last_run_id'] = $runId
        PHP-->>PHP: jsonResponse(200, {success:true, run_id, train_rows, test_rows})
    else PHP Throwable thrown inside try block
        PHP->>DB: rollBack() (deletes the 'running' row!)
        PHP-->>PHP: jsonResponse(500, {success:false, message:$e->getMessage()})
    end
```

Key architectural implications:
1. The DB transaction stays open across a potentially **300-second synchronous Python subprocess**, holding transaction locks for the full duration.
2. On Python failure (`empty($result['success'])`), PHP intentionally **commits** the `failed` status so the failure appears in run history and triggers `trg_pipeline_status_audit`.
3. On PHP exception (`catch (Throwable $e)`), `rollBack()` removes the `pipeline_runs` row completely — leaving the config JSON file (and any partial files Python wrote to `storage/uploads/clean/run_*`) orphaned on disk.
4. `config_json` saved in DB uses `json_encode($config)` (empty PHP arrays serialize as `[]`), whereas the file saved to disk casts `missing_values` and `case_normalization` to `(object)` (`L96-99`) so they serialize as `{}`.
