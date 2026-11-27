# Continuous Integration and Releases

This document inspects LocalDrop's GitHub Actions workflow, explains the difference between workflow build artifacts and published GitHub Releases, documents the repository's versioning history, and provides a repeatable release checklist.

---

## 1. GitHub Actions Workflow (`.github/workflows/build.yml`)

The CI pipeline is defined in [.github/workflows/build.yml](../.github/workflows/build.yml):

| Setting | Configuration | Details |
|---|---|---|
| **Triggers** | `push.tags: ["v*"]`, `workflow_dispatch` | Runs on any pushed version tag matching `v*` or when triggered manually in GitHub Actions |
| **Build matrix** | `os: [windows-latest, ubuntu-22.04]` | Runs natively on both OSes because PyInstaller cannot cross-compile |
| **Python version** | `3.11` (`actions/setup-python@v5`) | Installs dependencies via `pip install -r requirements-build.txt` |
| **Linux tooling** | Downloads `appimagetool-x86_64.AppImage` | Adds `appimagetool` to `GITHUB_PATH` and sets `APPIMAGE_EXTRACT_AND_RUN=1` (avoids needing FUSE inside CI containers) |
| **Build command** | `python build.py` | Produces `release/*` outputs per runner OS |
| **Artifact upload** | `actions/upload-artifact@v4` | Uploads `release/*` as `LocalDrop-windows-latest` and `LocalDrop-ubuntu-22.04` |

### Why `ubuntu-22.04`?
As noted in [README.md](../README.md#L27-L28), freezing a PyInstaller binary on an older Ubuntu LTS (`ubuntu-22.04`) links against an older `glibc`, improving compatibility across newer Linux distributions compared to building on `ubuntu-latest`.

---

## 2. Workflow Artifacts vs. Published GitHub Releases

Currently, [.github/workflows/build.yml](../.github/workflows/build.yml#L29-L32) **only** calls `actions/upload-artifact@v4`. It does **not** include a GitHub Release creation step (such as `softprops/action-gh-release` or `gh release create`).

| Aspect | GitHub Actions Workflow Artifacts (Current) | Published GitHub Releases (Not Automated) |
|---|---|---|
| **Audience** | Repository owner / logged-in GitHub users | Public end users via the repository's **Releases** page |
| **Retention** | Temporary (GitHub default artifact retention, e.g., 90 days) | Permanent until manually deleted |
| **Checksums** | Generated locally by `build.py` (`release/SHA256SUMS.txt`); included in `release/*` artifact uploads | Should be attached alongside release binaries |
| **Current verification** | Workflow YAML exists in repo; **no live CI run status has been verified** | **No published GitHub Releases have been verified** |

---

## 3. Version History & Versioning Strategy

Inspecting Git tags (`v0.0`–`v0.4`), `APP_VERSION` in `main.py`, and [CHANGELOG.md](../CHANGELOG.md) shows an inconsistent transition between development stage tags and packaged application versions:

| Git Tag / Snapshot | `APP_VERSION` in Code | Release / Docs Version | Summary |
|---|---|---|---|
| `v0.0` (`AirDrop_v0.0`) | None (`app.py`) | Prototype | CLI Flask server, QR image in browser, `secure_filename` |
| `v0.1` (`AirDrop_v0.1`) | None (`main.py`) | Prototype | PyQt5 GUI, folder picker, `run_windows.bat` / `run_linux.sh` |
| `v0.2` (`LocalDrop_v0.2`) | Footer `"LOCALDROP V1"` | `"V1"` / `"V1.1 polish"` | Rebrand to LocalDrop, 2-column UI, live received list, tray alerts, mobile progress bar |
| `v0.3` (`LocalDrop_v0.3`) | `"1.2.1"` | `1.2.0` & `1.2.1` | `netdiag.py`, `DeviceApprovals`, `BLOCKED_EXTENSIONS`, atomic `.part` writes, `build.py`, CI, tests |
| `v0.4` (`LocalDrop_v0.4`) | `"0.4.0"` | `0.4.0` | PC-to-phone file sharing (`SharedFiles`, `/shared`, `/download`, mobile **Receive from PC** tab) |

### Recommendation for Future Releases
Adopt strict **Semantic Versioning (`MAJOR.MINOR.PATCH`)** where `APP_VERSION` in `main.py`, the top entry in `CHANGELOG.md`, and the pushed Git tag (`vX.Y.Z`) always match. Because `1.2.1` already shipped in `v0.3` artifacts before `v0.4` set `0.4.0`, future public releases should either jump forward consistently (e.g., `v1.3.0` or `v0.5.0` with a clear note in `CHANGELOG.md`).

---

## 4. Build Reproducibility & Release Checklist

### Reproducibility Notes
- [requirements.txt](../requirements.txt) and [requirements-build.txt](../requirements-build.txt) use lower-bound pins (`>=`) rather than exact lockfile pins (`==`). Different build dates can pull newer minor versions of `Flask`, `Werkzeug`, `PyQt5`, or `PyInstaller`.
- CI runs `windows-latest` (which moves over time), whereas local Windows builds used Python `3.12.4` and Inno Setup `7`.

### Pre-Release Checklist
1. [ ] Align `APP_VERSION` in `main.py`, [CHANGELOG.md](../CHANGELOG.md), and target Git tag (`vX.Y.Z`).
2. [ ] Run automated test suite (`python -m unittest discover -s tests -v`) and confirm all tests pass.
3. [ ] Run `python build.py` on Windows and test `LocalDrop-Setup-<ver>.exe` end-to-end (install, Start Menu shortcut, firewall rule on Private/Public, launch, transfer, uninstall).
4. [ ] Test `LocalDrop-<ver>-linux-<arch>.tar.gz` or `.AppImage` on a target Linux distribution (or verify CI artifact on Ubuntu/Fedora).
5. [ ] Generate SHA-256 checksums for all release files (`Get-FileHash` / `sha256sum`).
6. [ ] Tag and push (`git tag -a vX.Y.Z -m "..." && git push origin vX.Y.Z`), inspect GitHub Actions run, and publish the verified artifacts to GitHub Releases.

---

**Next:** [Testing & Quality](09-testing.md) · [Troubleshooting](10-troubleshooting.md)  
**Related code:** [.github/workflows/build.yml](../.github/workflows/build.yml) · [build.py](../build.py) · [CHANGELOG.md](../CHANGELOG.md)
