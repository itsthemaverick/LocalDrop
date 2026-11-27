# Open Items & Verification Gaps

This document tracks every unverified artifact, untested scenario, missing screenshot, and repository gap so that no claim in LocalDrop's documentation exceeds observed evidence.

---

## 1. Build, Installer, and Platform Verification Gaps

| Item | Why It Matters | How to Verify | Owner |
|---|---|---|---|
| **Windows installer (`LocalDrop-Setup-0.4.0.exe`) end-to-end run** | [build/localdrop.iss](../build/localdrop.iss) defines Start Menu/desktop shortcuts, `netsh advfirewall` Private/Public rules, and uninstall cleanup, but only the rebuilt `dist/LocalDrop/LocalDrop.exe` launch has been verified. | Run `release/LocalDrop-Setup-0.4.0.exe` on a clean Windows 10/11 test machine; verify SmartScreen behavior, shortcut creation, `netsh advfirewall firewall show rule name="LocalDrop"`, phone transfer after install, and clean uninstallation. | Author |
| **Linux runtime & packaging (`.tar.gz` + `install.sh`, `.AppImage`)** | [build.py](../build.py#L206-L285) implements Linux packaging, and [netdiag.py](../netdiag.py#L649-L698) inspects `ufw`/`firewalld`, but none of these have been built or tested on a physical Linux system. | Build and run on Ubuntu 22.04+ (and optionally Fedora), verify PyQt5/XCB runtime libraries, `install.sh`, `.AppImage`, firewall commands, and a real phone transfer. | Author |
| **GitHub Actions CI & GitHub Releases** | [.github/workflows/build.yml](../.github/workflows/build.yml) exists and uploads workflow artifacts, but no live GitHub Actions execution or published GitHub Releases page has been verified, and the workflow does not auto-publish GitHub Releases. | Push a tag or trigger `workflow_dispatch` on GitHub, confirm both `windows-latest` and `ubuntu-22.04` jobs succeed, and optionally add a release-publishing step with SHA-256 checksums. | Author |

---

## 2. Functional & Edge-Case Testing Gaps

| Item | Why It Matters | How to Verify | Owner |
|---|---|---|---|
| **Multi-GB uploads, multi-file batches, interrupted transfers, simultaneous phones** | Only single-device small/medium transfers and local loopback benchmarks (`1`, `10`, `50 MiB`) are verified so far; real-world Wi-Fi behavior under large/interrupted/concurrent loads is unverified. | Perform physical phone transfers over a hotspot with: >1 GiB video, 20+ file batch, airplane-mode mid-upload interruption (confirm `.part` cleanup), and two concurrent phones. | Author |
| **Browser compatibility matrix** | Android mobile browser transfer is confirmed on Oppo A17, but specific browser names/versions (Android Chrome/Firefox, iOS Safari) are not systematically recorded. | Test QR scan, upload progress, and `Receive from PC` downloads on named browser versions on Android and iOS and record in [09-testing.md](09-testing.md). | Author |
| **Automated browser UI tests** | [tests/test_localdrop.py](../tests/test_localdrop.py) tests Flask routes via `test_client()` but does not test client-side JavaScript in [templates/index.html](../templates/index.html). | Add Playwright end-to-end tests covering file selection, XHR upload progress, error banner rendering, and `Receive from PC` tab polling. | Future PR |

---

## 3. Repository & Documentation Housekeeping

| Item | Why It Matters | How to Verify | Owner |
|---|---|---|---|
| **Consistent Semantic Versioning policy** | Repository history moved from `v0.0`–`v0.2` to `1.2.0`/`1.2.1` (`v0.3`) and then `0.4.0` (`v0.4`). | Choose a consistent forward SemVer version (e.g., `0.5.0` or `1.3.0`) for the next tagged release and keep `APP_VERSION`, `CHANGELOG.md`, and Git tag aligned. | Author |
| **Two manual screenshots pending** | Native Windows folder-picker dialog (`desktop-folder-selection.png`) and Inno Setup wizard (`windows-installer.png`) require interactive desktop capture. | Follow the capture checklist in [06-ui-and-design-system.md](06-ui-and-design-system.md#5-remaining-manual-capture-checklist) and commit both images to `docs/assets/screenshots/`. | Author |

---

**Next:** [Documentation Hub](README.md) · [Lessons & Roadmap](11-lessons-and-roadmap.md)
