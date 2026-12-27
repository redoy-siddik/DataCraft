# DataCraft Web UI & Educational Layer (Phase 3)

No-build-step, 100% offline vanilla ES-module SPA served directly by FastAPI on
`http://127.0.0.1:8765/`.

## Architecture

- **Shell**: `web/index.html` (no inline `<script>` tags, no external fonts, no CDN).
- **Styles** (`web/assets/css/`): `tokens.css` (navy sidebar + light/dark content
  tokens), `base.css`, `layout.css`, `components.css`, `wizard.css`.
- **Scripts** (`web/assets/js/`):
  - `api.js` — `fetch` wrapper reading `datacraft_csrf` → `X-CSRF-Token`, normalized
    `{error:{code,message,fields?}}` errors, automatic `401` redirect to `#/auth`.
  - `router.js` — hash router (`#/...`) with automatic cleanup hook cancelling active
    polling timers on navigation.
  - `state.js` — current user, app version, theme toggle persisted in `localStorage`
    (defaulting to `prefers-color-scheme`).
  - `ui.js` — `escapeHtml`, `toast`, `showModal`, `confirmModal`, `typedConfirmModal`,
    `statusBadge`, `formatBytes`, `formatDate`.
  - `icons.js` — inline SVG icons.
  - `main.js` — app bootstrap, persistent navy sidebar + topbar + user menu.
- **Views** (`web/assets/js/views/`): `auth.js`, `dashboard.js`, `datasets.js`,
  `wizard.js`, `runs.js`, `run_detail.js`, `learn.js`, `settings.js`.
- **Security**:
  - Every dynamic string rendered via `textContent` or `escapeHtml`.
  - HTML responses use CSP: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'`.
  - Profiling reports retain their stricter sandbox CSP (`sandbox allow-scripts allow-popups`, no `allow-same-origin`).

## Manual QA Checklist

Launch the dev server with:

```powershell
.venv\Scripts\python.exe scripts\dev.py
```

1. **Auth & CSRF**
   - [ ] Open `http://127.0.0.1:8765/` → redirects to `#/auth`.
   - [ ] Register a new account (username ≥ 3, password ≥ 8; no email/phone field).
   - [ ] Confirm duplicate username shows a friendly error message.
   - [ ] Sign out via topbar user chip → returns to `#/auth`; sign back in.
2. **Demo Dataset Import & Inspection**
   - [ ] On Dashboard, verify 4 KPI stat cards render with circular colored icon chips.
   - [ ] Go to Datasets → confirm 3 bundled synthetic datasets are labeled **Teaching dataset**.
   - [ ] Import **Student Performance** (`student_performance.csv`).
   - [ ] Click **Info** → modal lists column names, types, missing counts, and unique counts.
   - [ ] Click **Profile** → polls job and opens raw HTML profiling report in a new tab.
   - [ ] Upload a local CSV via drag-and-drop; verify `.xls` shows an error toast.
3. **9-Step Wizard & Run**
   - [ ] Click **Configure** on Student Performance → `#/wizard/{id}`.
   - [ ] Verify per-step collapsible **Why this matters** opens and links to `#/learn`.
   - [ ] Check live validation: mark target column for deletion → red issue badge & **Run Pipeline** disabled.
   - [ ] Navigate away and return → confirm draft state resumed from `localStorage`.
   - [ ] Complete settings (impute `study_hours`/`attendance_pct`=median, `department`=mode, case `department`/`tutoring`=lower, delete `student_id`, target `passed`, 80/20 stratified, encode categoricals, scale numeric, optional Hybrid PSO/RFE, target label).
   - [ ] Click **Run Pipeline** → progress panel shows elapsed timer & stage hints → completion summary.
4. **Run Details, Warnings & Downloads**
   - [ ] Open Run Details (`#/runs/{id}`) → manifest, versions, SHA-256, task, stratify flag, selected features.
   - [ ] Confirm every warning displays a plain-language explanation card underneath.
   - [ ] Download all 6 artifacts (`combined`, `separated`, `X_train`, `X_test`, `y_train`, `y_test`).
   - [ ] Click **Generate Clean Profile** → opens clean HTML profiling report in a new tab.
   - [ ] Delete a test run via confirm modal → removed from `#/runs`.
5. **Learn, Theme & Settings**
   - [ ] Open `#/learn` → click through all 9 articles including Glossary.
   - [ ] Toggle theme in topbar → sidebar stays dark navy; workspace toggles light ↔ dark and persists after page reload.
   - [ ] Open `#/settings` → verify username, change password, About shows logo + version + "by Mission-Zero".
6. **Two-Account Isolation & Danger Zone**
   - [ ] Register a second account in an incognito window → confirm Account A's datasets, runs, and reports are NOT visible and direct hash URLs show not-found errors.
   - [ ] In Settings → Danger Zone → delete the second account using typed-username confirmation → redirects to `#/auth`.
