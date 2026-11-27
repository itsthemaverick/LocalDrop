#!/usr/bin/env python3
"""Build LocalDrop into distributable software for the OS you are running on.

    pip install -r requirements-build.txt
    python build.py
    python build.py --package-only   # re-make installers without re-running PyInstaller

Windows -> release/LocalDrop-Setup-<ver>.exe   (needs Inno Setup 6; otherwise a portable .zip)
           release/LocalDrop-<ver>-windows-portable.zip
Linux   -> release/LocalDrop-<ver>-<arch>.AppImage   (needs `appimagetool` on PATH)
           release/LocalDrop-<ver>-linux-<arch>.tar.gz  (contains install.sh)

PyInstaller cannot cross-compile: run this on Windows for Windows and on Linux for Linux
(the included GitHub Actions workflow does both for you).
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_NAME = "LocalDrop"
DIST = ROOT / "dist"
BUILD = ROOT / "build"
RELEASE = ROOT / "release"
ASSETS = ROOT / "assets"
IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")


def read_version() -> str:
    match = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (ROOT / "main.py").read_text(encoding="utf-8"))
    return match.group(1) if match else "1.0.0"


VERSION = read_version()


def step(message: str) -> None:
    print(f"\n==> {message}")


# ---------------------------------------------------------------- icons
def make_icons() -> None:
    """Create assets/icon.png and assets/icon.ico if you haven't supplied your own."""
    png, ico = ASSETS / "icon.png", ASSETS / "icon.ico"
    if png.exists() and ico.exists():
        return
    from PIL import Image, ImageDraw

    ASSETS.mkdir(exist_ok=True)
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    white = (255, 255, 255, 255)
    cx = size // 2
    d.rounded_rectangle((32, 32, size - 32, size - 32), radius=220, fill=(230, 57, 70, 255))
    d.polygon([(cx, 220), (cx + 240, 480), (cx + 100, 480), (cx + 100, 660),
               (cx - 100, 660), (cx - 100, 480), (cx - 240, 480)], fill=white)
    d.rounded_rectangle((250, 740, size - 250, 800), radius=30, fill=white)
    if not png.exists():
        img.resize((512, 512), Image.LANCZOS).save(png)
    if not ico.exists():
        img.save(ico, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    print("generated app icons in assets/")


# ----------------------------------------------------------- pyinstaller
def run_pyinstaller() -> Path:
    if importlib.util.find_spec("PyInstaller") is None:
        sys.exit("PyInstaller is missing. Run:  pip install -r requirements-build.txt")

    for folder in (DIST, BUILD):
        shutil.rmtree(folder, ignore_errors=True)

    sep = ";" if IS_WINDOWS else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--windowed",
        "--name", APP_NAME,
        "--distpath", str(DIST),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--add-data", f"{ROOT / 'templates'}{sep}templates",
        "--add-data", f"{ASSETS}{sep}assets",
        "--exclude-module", "tkinter",
    ]
    if IS_WINDOWS:
        cmd += ["--icon", str(ASSETS / "icon.ico")]
    cmd.append(str(ROOT / "main.py"))

    step("Running PyInstaller")
    subprocess.run(cmd, check=True, cwd=ROOT)
    out = DIST / APP_NAME
    if not out.exists():
        sys.exit("PyInstaller finished but the output folder is missing.")
    return out


# --------------------------------------------------------------- windows
INNO_SCRIPT = r'''
[Setup]
AppId={{6F1D2C4E-8B7A-4E39-9A51-3C2F7B1A0D42}
AppName=@NAME@
AppVersion=@VERSION@
DefaultDirName={autopf}\@NAME@
DefaultGroupName=@NAME@
UninstallDisplayIcon={app}\@NAME@.exe
SetupIconFile=@ICON@
OutputDir=@OUTDIR@
OutputBaseFilename=@NAME@-Setup-@VERSION@
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked
Name: "firewallpublic"; Description: "Also allow on &Public networks (needed for most phone hotspots)"; Flags: checkedonce

[Files]
Source: "@SOURCE@\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\@NAME@"; Filename: "{app}\@NAME@.exe"
Name: "{autodesktop}\@NAME@"; Filename: "{app}\@NAME@.exe"; Tasks: desktopicon

[Run]
; Remove any existing rule so reinstalls/upgrades stay idempotent.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""@NAME@"""; Flags: runhidden; StatusMsg: "Updating Windows Firewall rule..."
; Allow phones on Private networks (and Public networks when the task above is checked).
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""@NAME@"" dir=in action=allow program=""{app}\@NAME@.exe"" profile=private enable=yes"; Tasks: not firewallpublic; Flags: runhidden; StatusMsg: "Allowing @NAME@ on Private networks..."
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""@NAME@"" dir=in action=allow program=""{app}\@NAME@.exe"" profile=private,public enable=yes"; Tasks: firewallpublic; Flags: runhidden; StatusMsg: "Allowing @NAME@ on Private and Public networks..."
Filename: "{app}\@NAME@.exe"; Description: "Launch @NAME@"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""@NAME@"""; Flags: runhidden; RunOnceId: "RemoveFirewallRule"
'''


def find_inno_compiler() -> str | None:
    """Find ISCC.exe for any installed Inno Setup version (newest first)."""
    override = os.environ.get("INNO_SETUP")  # full path to ISCC.exe, or the Inno folder
    if override:
        path = Path(override)
        if path.is_dir():
            path = path / "ISCC.exe"
        if path.exists():
            return str(path)

    found = shutil.which("iscc") or shutil.which("ISCC")
    if found:
        return found

    roots = [os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(str(Path(local) / "Programs"))   # per-user installs
    candidates = []
    for root in filter(None, roots):
        candidates += Path(root).glob("Inno Setup */ISCC.exe")
    candidates.sort(key=lambda p: p.parent.name, reverse=True)
    return str(candidates[0]) if candidates else None


def package_windows(app_dir: Path) -> None:
    step("Creating portable zip")
    archive = shutil.make_archive(
        str(RELEASE / f"{APP_NAME}-{VERSION}-windows-portable"), "zip", DIST, APP_NAME
    )
    print("  ->", archive)

    iscc = find_inno_compiler()
    if not iscc:
        print("\nInno Setup (ISCC.exe) not found, so no installer was built.\n"
              "Install it from https://jrsoftware.org/isinfo.php, or point to it with:\n"
              '  set INNO_SETUP=C:\\path\\to\\ISCC.exe\n'
              "then run:  python build.py --package-only")
        return

    step("Building the Windows installer (Inno Setup)")
    script = (INNO_SCRIPT
              .replace("@NAME@", APP_NAME)
              .replace("@VERSION@", VERSION)
              .replace("@ICON@", str(ASSETS / "icon.ico"))
              .replace("@OUTDIR@", str(RELEASE))
              .replace("@SOURCE@", str(app_dir)))
    BUILD.mkdir(exist_ok=True)
    iss = BUILD / "localdrop.iss"
    iss.write_text(script, encoding="utf-8")
    subprocess.run([iscc, str(iss)], check=True)
    print("  ->", RELEASE / f"{APP_NAME}-Setup-{VERSION}.exe")


# ----------------------------------------------------------------- linux
INSTALL_SH = """#!/bin/sh
# Installs LocalDrop for the current user (no root needed).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/LocalDrop"
APPS="$HOME/.local/share/applications"
mkdir -p "$DEST" "$APPS"
cp -r "$HERE/LocalDrop/." "$DEST/"
ICON="$(find "$DEST" -name icon.png | head -n 1)"
cat > "$APPS/localdrop.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=LocalDrop
Comment=Private local-network file transfer
Exec=$DEST/LocalDrop
Icon=$ICON
Terminal=false
Categories=Network;FileTransfer;
EOF
echo "LocalDrop installed. Find it in your application menu."
echo "If your phone cannot connect, open the ports:  sudo ufw allow 5000:5019/tcp"
"""

DESKTOP_FILE = """[Desktop Entry]
Type=Application
Name=LocalDrop
Comment=Private local-network file transfer
Exec=LocalDrop
Icon=LocalDrop
Terminal=false
Categories=Network;FileTransfer;
"""

APPRUN = """#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/LocalDrop/LocalDrop" "$@"
"""


def make_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def package_linux(app_dir: Path) -> None:
    arch = platform.machine() or "x86_64"

    step("Creating tar.gz with install.sh")
    staging = BUILD / "tarball"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    shutil.copytree(app_dir, staging / APP_NAME)
    install = staging / "install.sh"
    install.write_text(INSTALL_SH, encoding="utf-8")
    make_executable(install)
    tarball = RELEASE / f"{APP_NAME}-{VERSION}-linux-{arch}.tar.gz"
    with tarfile.open(tarball, "w:gz") as tar:
        tar.add(staging / APP_NAME, arcname=f"{APP_NAME}")
        tar.add(install, arcname="install.sh")
    print("  ->", tarball)

    tool = shutil.which("appimagetool")
    if not tool:
        print("\n`appimagetool` not found, so no AppImage was built.\n"
              "Download it from https://github.com/AppImage/appimagetool/releases, make it\n"
              "executable, put it on your PATH as `appimagetool`, and run build.py again.")
        return

    step("Building the AppImage")
    appdir = BUILD / f"{APP_NAME}.AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    (appdir / "usr" / "lib").mkdir(parents=True)
    shutil.copytree(app_dir, appdir / "usr" / "lib" / APP_NAME)
    (appdir / "AppRun").write_text(APPRUN, encoding="utf-8")
    make_executable(appdir / "AppRun")
    (appdir / f"{APP_NAME}.desktop").write_text(DESKTOP_FILE, encoding="utf-8")
    shutil.copy(ASSETS / "icon.png", appdir / f"{APP_NAME}.png")
    target = RELEASE / f"{APP_NAME}-{VERSION}-{arch}.AppImage"
    subprocess.run([tool, str(appdir), str(target)], check=True, env={**os.environ, "ARCH": arch})
    print("  ->", target)


def write_checksums() -> Path:
    """Write SHA256SUMS.txt for all distributable archives/installers in release/."""
    lines = []
    for item in sorted(RELEASE.iterdir()):
        if not item.is_file() or item.name == "SHA256SUMS.txt":
            continue
        digest = hashlib.sha256()
        with item.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
        lines.append(f"{digest.hexdigest()}  {item.name}")
    sums_path = RELEASE / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return sums_path


# ------------------------------------------------------------------ main
def main() -> None:
    print(f"Building {APP_NAME} {VERSION} on {platform.system()} {platform.machine()}")
    RELEASE.mkdir(exist_ok=True)
    make_icons()
    if "--package-only" in sys.argv and (DIST / APP_NAME).exists():
        step("Skipping PyInstaller (--package-only): using the existing dist/ build")
        app_dir = DIST / APP_NAME
    else:
        app_dir = run_pyinstaller()

    if IS_WINDOWS:
        package_windows(app_dir)
    elif IS_LINUX:
        package_linux(app_dir)
    else:
        shutil.make_archive(str(RELEASE / f"{APP_NAME}-{VERSION}-{sys.platform}"), "zip", DIST, APP_NAME)

    write_checksums()
    step("Done. Your files are in:")
    for item in sorted(RELEASE.iterdir()):
        print("  ", item)


if __name__ == "__main__":
    main()
