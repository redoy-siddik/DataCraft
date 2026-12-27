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

# 3. Compile per-user offline installer (outputs packaging\output\DataCraftSetup-0.1.0-x64.exe)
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

## Update Procedure

Run the newer `DataCraftSetup-<version>-x64.exe` directly over the existing install.
Application binaries under `%LOCALAPPDATA%\Programs\DataCraft` are updated in place;
user data under `%LOCALAPPDATA%\DataCraft` is preserved (additive SQLite migrations
run automatically on launch).

## Desktop Install & Manual QA Checklist

- [ ] Install `DataCraftSetup-0.1.0-x64.exe` on a clean Windows user account with **no internet** and **no admin**.
- [ ] Launch DataCraft from Start Menu (or optional Desktop icon); confirm no console window flashes.
- [ ] Verify login/register works, import a teaching dataset, run the 9-step wizard, download artifacts, open raw/clean profile reports.
- [ ] Close DataCraft and relaunch → confirm session cookie persisted (still signed in!).
- [ ] While DataCraft is open, launch it a second time → confirm existing window focuses and no second server spawns.
- [ ] Confirm `runtime.json` is cleaned up after closing the window.
- [ ] Uninstall from Windows Settings → confirm prompt defaults to **No** (keeping `%LOCALAPPDATA%\DataCraft`).
- [ ] Reinstall and verify previous accounts, datasets, and runs are still intact.
