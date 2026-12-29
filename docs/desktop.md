# DataCraft Desktop Shell & Offline Windows Installer (Phase 4)

DataCraft packages the localhost FastAPI server, offline web UI, and Python
preprocessing engine into a single per-user Windows desktop application powered by
`pywebview` (Microsoft Edge WebView2), PyInstaller (one-folder), and Inno Setup 6.

## Build Prerequisites

- Windows 10/11 (x64) with Python 3.12 virtualenv (`.venv`).
- Dev dependencies installed: `pip install -e ".[dev]"` (includes `pywebview`,
  `pyinstaller`, `pyinstaller-hooks-contrib`, `pillow`, `setuptools>=69,<81`).
- **Inno Setup 6** (`ISCC.exe`) — e.g. from <https://jrsoftware.org/isdl.php>
  (per-user install path on this machine:
  `C:\Users\User\AppData\Local\Programs\Inno Setup 6\ISCC.exe`).
- **Optional offline WebView2 redistributable** (for machines without WebView2):
  Download the **Evergreen Standalone Installer (x64)** from Microsoft's WebView2
  download page (`https://go.microsoft.com/fwlink/p/?LinkId=2124701`) and save it as:
  `packaging\redist\MicrosoftEdgeWebView2RuntimeSetup.exe`.
  `packaging\installer.iss` automatically bundles and silently runs it only if the
  target machine lacks the Evergreen WebView2 runtime.

## Build Commands

```powershell
# 1. Generate multi-size icon.ico and icon.png from branding/logo.jpg
.venv\Scripts\python.exe packaging\make_icons.py

# 2. Build one-folder desktop bundle (outputs dist\DataCraft\DataCraft.exe)
.venv\Scripts\pyinstaller.exe packaging\datacraft.spec --noconfirm

# 3. Compile per-user offline installer (outputs packaging\output\DataCraftSetup-0.1.3-x64.exe)
& "C:\Users\User\AppData\Local\Programs\Inno Setup 6\ISCC.exe" packaging\installer.iss
```

## Runtime Architecture & Paths

- **Install directory (app binaries)**: `%LOCALAPPDATA%\Programs\DataCraft`
  (`PrivilegesRequired=lowest`, no administrator rights required).
- **User data directory**: `%LOCALAPPDATA%\DataCraft`
  - `datacraft.db` (SQLite WAL)
  - `secret.key` (persisted cookie signing secret)
  - `uploads/raw/`, `runs/`, `reports/`
  - `webview/` (persistent WebView2 storage so session cookies survive restarts)
  - `logs/app.log` (rotating 5 MB × 3), `logs/faulthandler.log`, `logs/crash-*.log`
  - `runtime.json` (`{port, pid, version}`, removed on clean exit)
- **Single instance**: Windows named mutex `Local\DataCraft-SingleInstance`.
- **Port selection**: Binds `127.0.0.1:8765`, falling back to an OS-assigned free
  port if occupied by another process.

## Lab IT Note

- **No admin rights required**: Per-user installer writes only under
  `%LOCALAPPDATA%\Programs\DataCraft` and `%LOCALAPPDATA%\DataCraft`.
- **Windows SmartScreen**: Unsigned lab builds may show *"Windows protected your
  PC"*. Click **More info → Run anyway** (or code-sign the EXE/installer later).
- **Antivirus false positives**: PyInstaller bundles are occasionally flagged by
  heuristic scanners. If blocked, whitelist `%LOCALAPPDATA%\Programs\DataCraft`.
- **Offline lab operation**: Runtime makes zero external network requests — only
  localhost `127.0.0.1`.

## Upgrading

Run the newer `DataCraftSetup-<version>-x64.exe` directly over the existing install.
No uninstall is required. Application binaries and bundled web assets under the install
directory (default `%LOCALAPPDATA%\Programs\DataCraft`, or your chosen directory) are
force-overwritten (`ignoreversion`), while user data under `%LOCALAPPDATA%\DataCraft`
is preserved (additive SQLite migrations run automatically on launch).

Static HTML is served with `Cache-Control: no-store`, `Pragma: no-cache`, and
`Expires: 0`. `/assets/*` uses `Cache-Control: no-cache` with ETag revalidation, and
CSS/JS URLs (including ES module sub-imports) are automatically cache-busted with
`?v=<version>`.

On version change, the desktop shell opens `/?v=<version>` and **automatically purges**
only `Cache`, `Code Cache`, and `GPUCache` directories under
`%LOCALAPPDATA%\DataCraft\webview\EBWebView` (tracked via `webview_version.txt`).
Cookies, `Local Storage`, `Session Storage`, `Preferences`, accounts, datasets, runs,
and reports are preserved. A self-healing `version.js` beacon also compares
`UI_VERSION` against `/api/health` on load and displays both versions in Settings → About.

### Troubleshooting: rare stale UI after upgrade

If WebView2 ever displays cached UI assets from an earlier version (fallback):

1. Close DataCraft completely.
2. Delete **only** the cache folder(s) matching `%LOCALAPPDATA%\DataCraft\webview\EBWebView\Default\Cache*` (keeps all datasets, runs, reports, and accounts; may require signing back in if cookies/cache are cleared together).
3. Relaunch DataCraft.

## Desktop Install & Manual QA Checklist

- [ ] **Close any running DataCraft window**, then install `DataCraftSetup-0.1.3-x64.exe` directly over the existing install (no uninstall) with **no internet** and **no admin**.
- [ ] In Settings → About, confirm **App version** and **UI version** both read `0.1.3` with no mismatch badge.
- [ ] Launch DataCraft from Start Menu (or optional Desktop icon); confirm no console window flashes.
- [ ] Register/login, import a teaching dataset → verify upload success panel appears with **Configure pipeline →**, **Generate profile**, and **View all datasets**, and the new row is highlighted.
- [ ] Run **Raw Profile** from Datasets (or success panel) → confirm job completes and opens inside the in-app **`#/reports/{id}`** iframe viewer; click **Save Report HTML** and verify the file saves to disk.
- [ ] Open the 9-step wizard → verify Step 4 Split numeric input and slider stay synced (and clamp to 50–95 on blur).
- [ ] On Review & Run → verify readable grouped summary cards appear and **Raw JSON (advanced)** is collapsed.
- [ ] Run the pipeline → open Run Details → click **Generate Clean Profile** → verify job completes and opens inside **`#/reports/{id}`**; click **Save Report HTML**.
- [ ] Test **all 6 downloads** from Run Details (and quick buttons on wizard completion): `combined.csv`, `separated.zip`, `X_train.csv`, `X_test.csv`, `y_train.csv`, `y_test.csv` — verify Save dialog appears and saves valid non-empty files.
- [ ] Open Settings → **Downloads** (desktop only) → toggle **Ask where to save each file** OFF, pick a default folder, download an artifact, and confirm it saves directly into that folder without prompting.
- [ ] Close DataCraft and relaunch → confirm session cookie persisted (still signed in!).
- [ ] While DataCraft is open, launch it a second time → confirm existing window focuses and no second server spawns.
- [ ] Confirm `runtime.json` is cleaned up after closing the window.
- [ ] Uninstall from Windows Settings → confirm prompt defaults to **No** (keeping `%LOCALAPPDATA%\DataCraft`).
- [ ] Reinstall and verify previous accounts, datasets, and runs are still intact.
