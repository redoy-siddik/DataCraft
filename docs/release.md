# DataCraft Release & Lab Deployment Guide

## Release Checklist

1. Bump version consistently in:
   - `src/datacraft/__init__.py` (`__version__`)
   - `pyproject.toml` (`[project].version`)
   - `packaging/installer.iss` (`#define AppVersion`)
2. Update `CHANGELOG.md` with release highlights and date.
3. Run verification locally:
   ```powershell
   ruff check .
   pytest -q
   ```
4. Commit the release bump on `main`.
5. Tag locally and push when ready:
   ```powershell
   git tag vX.Y.Z
   git push origin main --tags
   ```
6. GitHub Actions (`.github/workflows/release.yml`) runs the test gate, builds
   `dist\DataCraft\DataCraft.exe`, caches/downloads the WebView2 Evergreen Standalone
   x64 redistributable, compiles `DataCraftSetup-X.Y.Z-x64.exe` with Inno Setup 6,
   and attaches the installer to the GitHub Release using `GITHUB_TOKEN`.

## Distribution Modes (Public vs Private Repo)

The repository and workflows work identically in **both** visibility modes (using
only `GITHUB_TOKEN`, with zero public-only assumptions):

- **Public repository**: Students and instructors can download
  `DataCraftSetup-*.exe` directly from the repository's **Releases** page.
- **Private repository** *(e.g. while institutional permission is pending)*:
  Release assets are visible only to repository collaborators. The maintainer
  downloads `DataCraftSetup-*.exe` from Releases and distributes it to lab PCs via
  shared network drive or USB flash drive (the installer is completely offline).

### GitHub Actions Minutes Note

- **Public repos**: Unlimited free GitHub Actions minutes.
- **Private repos (Free plan)**: 2,000 minutes/month included; **Windows runners
  bill at 2×** (10 wall-clock minutes = 20 billed minutes). Both workflows enable
  `concurrency` (`cancel-in-progress: true`) and pip/WebView2 caching to minimize
  consumed minutes.

## Lab Deployment

- **Per-user install (no admin required)**: Installs under
  `%LOCALAPPDATA%\Programs\DataCraft` (`PrivilegesRequired=lowest`).
- **User data location**: `%LOCALAPPDATA%\DataCraft` (SQLite DB, uploads, runs,
  reports, logs, persistent WebView2 storage).
- **Offline install**: Bundles Microsoft Edge WebView2 Evergreen Standalone x64
  (`1.3.x`), installed silently only if missing on the target machine.
- **Windows SmartScreen**: Unsigned builds show *"Windows protected your PC"*.
  Instruct students/IT to click **More info → Run anyway**, or sign the binaries.
- **Antivirus false positives**: If heuristic AV flags the PyInstaller bundle,
  whitelist `%LOCALAPPDATA%\Programs\DataCraft`.
- **Upgrading**: Run the newer `DataCraftSetup-<version>-x64.exe` directly over the
  existing install (close DataCraft first; no uninstall needed). Disk assets are
  force-overwritten (`ignoreversion`), WebView2 HTTP caches auto-purge on version
  change, and all user data in `%LOCALAPPDATA%\DataCraft` is preserved.

## Optional Code Signing Outline

Code signing removes SmartScreen warnings:

1. **Commercial OV/EV certificate** (e.g. DigiCert, Sectigo, Azure Trusted Signing):
   Use `signtool.exe sign /tr http://timestamp.digicert.com /td sha256 /fd sha256`
   on both `dist\DataCraft\DataCraft.exe` (before Inno Setup) and
   `packaging\output\DataCraftSetup-<version>-x64.exe` (after Inno Setup).
2. **Lab-internal self-signed certificate**:
   Generate a self-signed code-signing cert with `New-SelfSignedCertificate`, sign
   both EXEs via `signtool.exe`, and deploy the public `.cer` into lab PCs'
   *Trusted Root Certification Authorities* and *Trusted Publishers* stores via Group
   Policy. (Only trusted on machines where IT imports the certificate.)
