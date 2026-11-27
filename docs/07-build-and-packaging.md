# Build and Packaging

This document explains how LocalDrop is built from Python source into standalone Windows and Linux distribution artifacts, how bundled resources are resolved at runtime, and which build outputs have been verified versus left untested.

---

## 1. Python Environment & Running from Source

Runtime dependencies are listed in [requirements.txt](../requirements.txt) and build dependencies in [requirements-build.txt](../requirements-build.txt):

| File | Contents | Purpose |
|---|---|---|
| [requirements.txt](../requirements.txt) | `Flask>=2.3`, `PyQt5>=5.15`, `qrcode[pil]>=7.4` | Running LocalDrop from source and running tests |
| [requirements-build.txt](../requirements-build.txt) | `-r requirements.txt`, `pyinstaller>=6.0`, `Pillow>=10.0` | Freezing executables and generating fallback app icons |

```powershell
# Run from source (Windows / Linux)
pip install -r requirements.txt
python main.py
```

The earliest source releases (`v0.1` and `v0.2`) also shipped `run_windows.bat` and `run_linux.sh` to auto-create `.venv`; those scripts were removed in commit `b364ad6` (`v0.3`) when [build.py](../build.py) replaced them with packaged binaries and installers.

---

## 2. Unified Build Orchestrator (`build.py`)

[build.py](../build.py) automates icon generation, PyInstaller freezing, and OS-specific packaging:

```powershell
pip install -r requirements-build.txt
python build.py
python build.py --package-only   # Re-package dist/LocalDrop without re-running PyInstaller
```

### Build Steps Executed by `build.py`
1. **Read version ([`read_version()`](../build.py#L39-L41)):** Parses `APP_VERSION` directly from `main.py` using regex (`"0.4.0"` in the current codebase).
2. **Icons ([`make_icons()`](../build.py#L52-L73)):** Checks for `assets/icon.png` and `assets/icon.ico`; if either is missing, draws a 1024×1024 rounded red icon with Pillow and exports `icon.png` (`512×512`) and multi-size `icon.ico` (`16` to `256` px). Both files are already committed under `assets/`.
3. **PyInstaller freeze ([`run_pyinstaller()`](../build.py#L77-L105)):** Cleans `build/` and `dist/`, then invokes:

```text
python -m PyInstaller --noconfirm --clean --windowed \
  --name LocalDrop --distpath dist --workpath build --specpath build \
  --add-data templates<sep>templates --add-data assets<sep>assets \
  --exclude-module tkinter [--icon assets/icon.ico] main.py
```

(`;` separator on Windows, `:` on Linux; `--icon` is passed on Windows.)

### Why One-Directory (`--onedir`) Instead of `--onefile`?
[build.py](../build.py#L77-L105) uses PyInstaller's default **one-directory** layout (`dist/LocalDrop/LocalDrop.exe` + `dist/LocalDrop/_internal/`) rather than `--onefile`:
- **Faster startup:** Avoids decompressing ~50 MB of Qt/Python binaries into a temporary `%TEMP%\_MEI*` directory on every launch.
- **Installer synergy:** Inno Setup compresses the entire `dist/LocalDrop/` tree cleanly with `Compression=lzma2` and `SolidCompression=yes`, yielding a smaller installer (`35.4 MB` for `LocalDrop-Setup-0.4.0.exe` vs `49.0 MB` for the portable `.zip`).
- **Firewall stability:** The installed executable path (`{app}\LocalDrop.exe`) remains fixed for Windows Defender Firewall rules, whereas `--onefile` temporary paths can complicate rule matching or antivirus heuristics.

### Resource Path Resolution (`sys._MEIPASS`)
In frozen builds, PyInstaller sets `sys._MEIPASS` to `dist/LocalDrop/_internal/`. Both `Flask(..., template_folder=str(resource_path("templates")))` ([main.py](../main.py#L143)) and `resource_path("assets/icon.png")` ([main.py](../main.py#L1474)) use `resource_path()` so templates and icons resolve identically from source and in packaged builds. Hidden imports were not needed in [LocalDrop.spec](../build/LocalDrop.spec#L9) (`hiddenimports=[]`); PyInstaller collects `Flask`, `Werkzeug`, `Jinja2`, `PyQt5`, `qrcode`, `PIL`, and `netdiag` automatically via static analysis.

---

## 3. Windows Packaging (Portable ZIP & Inno Setup Installer)

When run on Windows, [`package_windows()`](../build.py#L176-L202):
1. Creates `release/LocalDrop-<VERSION>-windows-portable.zip` using `shutil.make_archive`.
2. Searches for Inno Setup's `ISCC.exe` ([`find_inno_compiler()`](../build.py#L151-L173)) via `INNO_SETUP` env var, `PATH`, or `Program Files (x86)` / `Program Files` / `%LOCALAPPDATA%\Programs\Inno Setup *`.
3. Writes `build/localdrop.iss` from the `INNO_SCRIPT` template and runs `ISCC.exe`.

### Key Inno Setup Directives ([build/localdrop.iss](../build/localdrop.iss))
- **64-bit Program Files install:** `DefaultDirName={autopf}\LocalDrop`, `ArchitecturesAllowed=x64compatible`, `ArchitecturesInstallIn64BitMode=x64compatible`, `PrivilegesRequired=admin` (needed for `Program Files` and `netsh advfirewall`).
- **Tasks:**
  - `desktopicon` (unchecked by default): optional desktop shortcut.
  - `firewallpublic` (`Flags: checkedonce`): **"Also allow on Public networks (needed for most phone hotspots)"**.
- **Shortcuts (`[Icons]`):** Creates Start Menu entry `{group}\LocalDrop` and optional desktop icon.
- **Idempotent firewall configuration (`[Run]`):**
  1. Deletes any existing rule named `"LocalDrop"` so upgrades do not stack duplicate rules.
  2. Adds an inbound `allow` rule for `{app}\LocalDrop.exe` with `profile=private` (if `firewallpublic` is unchecked) or `profile=private,public` (if checked).
  3. Offers a post-install **"Launch LocalDrop"** checkbox.
- **Cleanup (`[UninstallRun]`):** Deletes the `"LocalDrop"` Windows Firewall rule on uninstall.

### Windows Defender SmartScreen & Code Signing
Neither `LocalDrop.exe` nor `LocalDrop-Setup-0.4.0.exe` is signed with an Authenticode code-signing certificate (`codesign_identity=None` in [LocalDrop.spec](../build/LocalDrop.spec#L33)). Windows SmartScreen will display an **"Unknown publisher"** warning until the binary builds reputation or is signed with a trusted certificate.

---

## 4. Linux Packaging (`.tar.gz` + `install.sh` and AppImage)

When run on Linux, [`package_linux()`](../build.py#L249-L284) produces:
1. **`release/LocalDrop-<VERSION>-linux-<arch>.tar.gz`:** Contains `LocalDrop/` (PyInstaller output) and `install.sh`, which installs to `~/.local/share/LocalDrop` without `root`, locates `icon.png`, writes `~/.local/share/applications/localdrop.desktop`, and reminds the user about `sudo ufw allow 5000:5019/tcp`.
2. **`release/LocalDrop-<VERSION>-<arch>.AppImage`** (when `appimagetool` is on `PATH`): Stages `build/LocalDrop.AppDir/` containing `usr/lib/LocalDrop/`, executable `AppRun`, `LocalDrop.desktop`, and `LocalDrop.png`, then invokes `appimagetool`.

---

## 5. Artifact Verification Matrix

| Artifact | Location | Present in Workspace | Verification Status |
|---|---|---|---|
| Windows frozen app | `dist/LocalDrop/LocalDrop.exe` (`5,897,190` bytes) | Yes | **Verified:** Rebuilt with footer attribution, launched directly in session; opened GUI window and bound `0.0.0.0:5000` |
| Windows portable ZIP | `release/LocalDrop-0.4.0-windows-portable.zip` (`49,007,360` bytes) | Yes | **Built;** archive extraction/run not separately executed |
| Windows Inno Setup installer | `release/LocalDrop-Setup-0.4.0.exe` (`35,396,209` bytes) | Yes | **Built;** end-to-end install wizard, shortcuts, firewall rules, and uninstall **not yet tested** |
| Linux `.tar.gz` + `install.sh` | Generated by `build.py` on Linux | No | **Unverified:** Not built or executed on a physical Linux system |
| Linux `.AppImage` | Generated by `build.py` with `appimagetool` | No | **Unverified:** Not built or executed on a physical Linux system |
| Checksums | `release/SHA256SUMS.txt` (`197` bytes) | Yes | **Verified:** Generated automatically by `write_checksums()` in [build.py](../build.py) |

> [!NOTE]
> `dist/` and `release/` were rebuilt locally after adding the `github.com/itsthemaverick` footer attribution and `SHA256SUMS.txt` generation.

---

**Next:** [CI/CD and Releases](08-ci-cd-and-releases.md) · [Testing & Quality](09-testing.md)  
**Related code:** [build.py](../build.py) · [build/localdrop.iss](../build/localdrop.iss) · [build/LocalDrop.spec](../build/LocalDrop.spec) · [requirements-build.txt](../requirements-build.txt)
