# LocalDrop — Two-Minute Engineering & Portfolio Summary

LocalDrop is an open-source Python desktop application and embedded web service for two-way file transfer between a phone and a PC over a local Wi-Fi network or mobile hotspot without internet access or cloud relays. This summary gives recruiters, hiring managers, and senior engineers a concise overview of the product, the author's engineering contribution, verifiable code evidence, resume bullets, and interview talking points.

---

## Visual Product Overview

| Desktop Application (PyQt5 + Embedded Flask) | Mobile Browser Interface (No Internet Required) |
|---|---|
| ![LocalDrop desktop window showing storage folder, QR pairing code, shared file queue, and received files](assets/screenshots/desktop-main-window.png) | ![LocalDrop mobile web interface running on Android with no internet connection](assets/screenshots/mobile-homepage.jpg) |

> **Animated workflow:** See [localdrop-workflow.gif](assets/demos/localdrop-workflow.gif) for the full Phone ↔ Desktop transfer sequence.

---

## Product Summary

- **The problem:** Moving photos, PDFs, and files between a phone and a Windows/Linux PC typically relies on USB cables, messaging apps, or cloud storage that require internet connectivity and upload personal files to third-party servers.
- **How LocalDrop works:** Opening LocalDrop starts a threaded Flask/Werkzeug HTTP server bound to `0.0.0.0` (ports `5000`–`5019`), detects the best local Wi-Fi or Windows Mobile Hotspot IPv4 address via [netdiag.py](../netdiag.py), and renders a QR code containing a fresh 160-bit per-launch token. Scanning the QR code opens a mobile-friendly browser UI ([templates/index.html](../templates/index.html)) for **Send to PC** uploads and **Receive from PC** downloads—no companion mobile app required.
- **Why it is technically interesting:** It integrates five layers in one cohesive codebase: OS-level network/firewall diagnostics (`Get-NetConnectionProfile`, `HNetCfg.FwPolicy2`, `ip addr`, `ufw`/`firewalld`), a multi-threaded HTTP server (`make_server`), a PyQt5 desktop GUI synchronized via `pyqtSignal` and locks, defensive upload handling (private-IP filtering, interactive device approval, filename sanitisation, atomic `.part` + `os.replace` writes), and PyInstaller + Inno Setup packaging.
- **Author's contribution:** Built by [`github.com/itsthemaverick`](https://github.com/itsthemaverick), progressing from early Oppo A17 hotspot `ping`/SMB experiments (`v0.0` CLI prototype) to a two-way PyQt5 desktop application (`v0.4.0`), Windows `.exe` executable, Inno Setup installer, automated test suite, and GitHub Actions CI configuration. AI assistants and documentation were used as development aids while the author defined the workflow, architecture, integration, networking debugging, and end-to-end transfer verification.
- **Repository & distribution:**
  - **Source repository:** [github.com/itsthemaverick/LocalDrop](https://github.com/itsthemaverick/LocalDrop)
  - **Install / Run:** Built on Windows (`release/LocalDrop-Setup-0.4.0.exe` and `LocalDrop-0.4.0-windows-portable.zip`) or run from source with `pip install -r requirements.txt && python main.py`. Note: `LocalDrop.exe` launch is verified locally; end-to-end Inno Setup wizard operations, Linux builds, and GitHub Releases publication remain unverified (see [open-items.md](open-items.md)).

---

## Technology Stack

- **Desktop GUI & System Integration:** Python `3.12`, `PyQt5`, `QSystemTrayIcon`, `QPainter` (`QRWidget`), `ctypes` (Windows AppUserModelID & UAC elevation)
- **Embedded HTTP Server:** `Flask`, `Werkzeug` (`make_server(..., threaded=True)`), `qrcode[pil]`, `Pillow`
- **Network & Firewall Diagnostics:** Standard library `socket`, `ipaddress`, `subprocess`, PowerShell (`Get-NetIPAddress`, `Get-NetConnectionProfile`, `HNetCfg.FwPolicy2`), Linux `ip`, `ufw`, `firewalld`
- **Mobile Frontend:** Vanilla HTML5, CSS3, JavaScript (`FormData`, `XMLHttpRequest.upload` progress events, `fetch()` polling)
- **Packaging & CI:** `PyInstaller` (one-dir `--windowed`), `Inno Setup` (`localdrop.iss`), `.github/workflows/build.yml` (`windows-latest`, `ubuntu-22.04`)
- **Testing & Benchmarking:** `unittest` (20 tests passing), reproducible `scripts/benchmark.py`

---

## Skills Demonstrated & Code Verification

| Skill Demonstrated | Where to Verify in Repository |
|---|---|
| **Python development** | Modular dataclasses, context/state managers, cross-platform config/logging in [main.py](../main.py) and [netdiag.py](../netdiag.py) |
| **Networking** | Multi-adapter IPv4 scoring, virtual/VPN filtering, Windows Mobile Hotspot (`192.168.137.1`) detection, socket probing, `0.0.0.0` binding in [netdiag.py](../netdiag.py) & [`start_server()`](../main.py#L1141-L1172) |
| **Backend development** | Flask routes `/`, `/upload/<token>`, `/shared/<token>`, `/download/<token>/<file_id>`, `413`/`507` handlers in [main.py](../main.py#L412-L532) |
| **GUI engineering** | Two-column dark PyQt5 interface, custom `QRWidget`, drag-and-drop, tray notifications in [`LocalDropWindow`](../main.py#L818-L1457) |
| **Concurrency** | `Werkzeug` daemon threads, [`UploadSignals`](../main.py#L148-L158) Qt signal bridge, `threading.Lock` / `threading.Event` in `DeviceApprovals`, `SharedFiles`, `RequestTracker` |
| **Security** | 160-bit `TOKEN`, `secrets.compare_digest`, `is_local_client()`, `DeviceApprovals`, `safe_filename()`, `BLOCKED_EXTENSIONS`, atomic `.part` + `os.replace`, security headers in [05-security.md](05-security.md) |
| **Frontend development** | Responsive mobile two-tab SPA, custom dropzone, XHR upload progress, live polling in [templates/index.html](../templates/index.html) |
| **Packaging** | PyInstaller `--windowed` one-dir build, `sys._MEIPASS` resolution, Pillow icon fallback in [build.py](../build.py) & [`resource_path()`](../main.py#L61-L64) |
| **Distribution** | Windows portable `.zip` and Inno Setup script (`localdrop.iss` with `netsh advfirewall` rules); Linux `.tar.gz`/AppImage build logic in [build.py](../build.py#L109-L284) *(installer & Linux runs unverified)* |
| **Testing** | 20 automated unit/integration tests in [tests/test_localdrop.py](../tests/test_localdrop.py) + reproducible loopback benchmark in [scripts/benchmark.py](../scripts/benchmark.py) |
| **CI/CD** | Multi-OS build matrix (`windows-latest`, `ubuntu-22.04`) configured in [.github/workflows/build.yml](../.github/workflows/build.yml) *(live GitHub Actions run unverified)* |

---

## Resume Bullets (Three Tailored Versions)

### 1. Technical Software Engineering Resume
- Built **LocalDrop**, a cross-platform Python/PyQt5 desktop application with an embedded threaded Flask/Werkzeug server enabling two-way phone-to-PC file transfers over local Wi-Fi/hotspots without internet or cloud relays.
- Engineered OS-level network diagnostics (`netdiag.py`) to rank physical Wi-Fi and Windows Mobile Hotspot (`192.168.137.0/24`) adapters ahead of VPN/WSL interfaces, inspect Windows Firewall profiles (`HNetCfg.FwPolicy2`), and trigger UAC firewall configuration.
- Implemented defense-in-depth upload controls—160-bit per-launch QR token (`secrets.compare_digest`), private-IP client filtering, blocking per-IP `DeviceApprovals`, `safe_filename()` traversal/reserved-name sanitisation, and atomic `.part` + `os.replace` writes—verified by 20 `unittest` cases.
- Automated Windows packaging (`PyInstaller` + `Inno Setup` with idempotent `netsh` firewall rules), Linux `.tar.gz`/AppImage staging, and GitHub Actions build workflows (`build.py`, `.github/workflows/build.yml`).

### 2. AI / CS Undergraduate Resume
- Designed and shipped **LocalDrop** (`v0.0` CLI prototype → `v0.4.0` desktop product), bridging a PyQt5 GUI and an embedded Flask HTTP server via `pyqtSignal` and thread-safe locks for offline phone ↔ PC file sharing.
- Built a responsive mobile web UI (`HTML/CSS/JS`) with `XMLHttpRequest` upload progress tracking and live polling, paired via dynamically generated QR codes without requiring a native mobile app.
- Diagnosed cross-layer networking and frontend/backend bugs across Windows 10 and Android hotspot setups, adding automated unit tests (20 passing) and a reproducible loopback throughput benchmark (`scripts/benchmark.py`).

### 3. General Software Development Resume
- Developed **LocalDrop**, a desktop and mobile-browser file-transfer tool that moves files directly between phones and computers over local Wi-Fi or a mobile hotspot with no internet connection or cloud account.
- Implemented configurable storage destinations, drag-and-drop PC-to-phone file sharing, desktop system-tray alerts, real-time mobile upload progress, and in-app connection self-testing.
- Packaged the Python application into a standalone Windows executable (`LocalDrop.exe`), portable `.zip`, and Windows installer (`LocalDrop-Setup-0.4.0.exe`).

---

## Portfolio / LinkedIn Description

> **LocalDrop — Local-Network Phone ↔ PC File Transfer Application**
>
> LocalDrop began as a networking experiment connecting Windows 10 PCs over an Android phone hotspot (`ping` and local IPv4 discovery) and grew into a packaged desktop application for two-way file transfers without internet access or cloud storage.
>
> Built with Python, PyQt5, Flask/Werkzeug, and a mobile-friendly HTML/CSS/JS interface, LocalDrop runs an embedded local HTTP server paired via a per-launch QR code. Users can send files from a phone browser with real-time upload progress or share documents from the desktop app via drag-and-drop. The codebase includes multi-adapter IP ranking (`netdiag.py`) to avoid VPN/virtual interface conflicts, Windows/Linux firewall detection, interactive per-device approval prompts, atomic `.part` file writes, 20 automated `unittest` cases, and a PyInstaller + Inno Setup build pipeline.
>
> Source & engineering docs: https://github.com/itsthemaverick/LocalDrop

---

## Interview Preparation: 10 Engineering Questions & Grounded Answers

1. **How does LocalDrop work without internet access?**  
   Both the phone and PC share a local IPv4 subnet (such as a phone's IEEE 802.11 hotspot or home router). ARP resolves IP addresses to MAC addresses at Layer 2, and HTTP over TCP flows directly between the phone's browser and LocalDrop's embedded Flask server without crossing an ISP gateway or cloud relay ([02-networking-fundamentals.md](02-networking-fundamentals.md)).

2. **Why bind the Flask server to `0.0.0.0` instead of `127.0.0.1` or the detected Wi-Fi IP?**  
   Binding `127.0.0.1` accepts connections only from the same PC, blocking the phone. Binding one specific LAN IP would break whenever the user switches adapters in the **Address** dropdown or reconnects to a different network. Binding `0.0.0.0` (`make_server("0.0.0.0", port, app, threaded=True)`) listens on all active IPv4 interfaces simultaneously while `netdiag.py` updates only the advertised QR URL.

3. **Why did you use TCP/HTTP instead of UDP or Bluetooth?**  
   HTTP over TCP (RFC 9293 / RFC 9110) gives reliable, ordered, congestion-controlled byte delivery and lets any smartphone browser act as the client with zero mobile app installation—unlike Bluetooth OBEX/RFCOMM or custom UDP framing.

4. **How do PyQt5 and Flask run in the same process without freezing the UI?**  
   Qt runs its event loop (`qt_app.exec_()`) on the main thread, while Werkzeug's `make_server(..., threaded=True)` runs `serve_forever()` inside a background daemon thread. Background probes and HTTP handlers never touch Qt widgets directly; they emit signals on [`UploadSignals`](../main.py#L148-L158), which Qt delivers safely to main-thread slots.

5. **How is thread safety handled during concurrent uploads, device approvals, and file sharing?**  
   `SharedFiles`, `RequestTracker`, and `DeviceApprovals` each protect mutable state with `threading.Lock`. `DeviceApprovals.check(ip)` creates one `threading.Event` per unseen IP, signals the GUI for a modal `QMessageBox`, and blocks the HTTP worker thread up to 90 seconds until `resolve()` sets the event (`closeEvent` calls `release_all()`). File writes avoid filename races using `open(candidate, "xb")` in [`reserve_destination()`](../main.py#L381-L394).

6. **How do you prevent corrupt partial files or path-traversal attacks on upload?**  
   [`safe_filename()`](../main.py#L362-L374) normalizes Unicode (`NFC`), strips directory components (`/` and `\`), removes illegal Windows/POSIX characters, prefixes Windows reserved device names (`CON`, `NUL`, etc.), and truncates stems to 200 UTF-8 bytes. [`upload()`](../main.py#L475-L483) checks free disk space (`MIN_FREE_BYTES = 50 MiB`), writes to `<name>.part`, promotes atomically with `os.replace(part, final)`, and deletes both on any exception.

7. **What are the real boundaries of LocalDrop's security model?**  
   LocalDrop verifies local-subnet IPs (`is_local_client`), uses a 160-bit per-launch token with `secrets.compare_digest`, prompts before trusting new IPs (`DeviceApprovals`), and blocks 24 executable/script extensions (`BLOCKED_EXTENSIONS`). However, traffic is **plaintext HTTP** (no TLS), the token travels in URLs, there is no rate limiting, and `DeviceApprovals` caches by IPv4 address. Therefore, LocalDrop is strictly for trusted private Wi-Fi or personal hotspots ([05-security.md](05-security.md)).

8. **Why does `build.py` use PyInstaller one-directory mode instead of `--onefile`, and how do templates load?**  
   One-dir (`dist/LocalDrop/`) avoids decompressing Qt/Python binaries into `%TEMP%` on every startup, gives Inno Setup a fixed `{app}\LocalDrop.exe` path for firewall rules, and compresses better inside the LZMA2 installer. [`resource_path()`](../main.py#L61-L64) checks `sys._MEIPASS` first so `templates/index.html` and `assets/` load identically from source and frozen builds.

9. **What does the Windows installer configure, and what remains unverified?**  
   `build/localdrop.iss` installs to `{autopf}\LocalDrop`, creates Start Menu (and optional desktop) shortcuts, and runs idempotent `netsh advfirewall` commands to allow `LocalDrop.exe` on Private (and by default Public) profiles, removing the rule on uninstall. While `LocalDrop.exe` launches and binds port `5000`, end-to-end execution of `LocalDrop-Setup-0.4.0.exe` and Linux `.AppImage`/`.tar.gz` targets remain unverified ([07-build-and-packaging.md](07-build-and-packaging.md), [open-items.md](open-items.md)).

10. **What are LocalDrop's current limitations and what would you redesign next?**  
    Key limitations include plaintext HTTP, URL-carried tokens, a 1,484-line monolithic `main.py`, lack of resumable chunked uploads, and unverified Linux/CI release runs. Next steps are splitting `main.py` into UI/server/storage modules, moving tokens out of action URLs, adding Playwright browser integration tests, and exploring local HTTPS with QR certificate pinning ([11-lessons-and-roadmap.md](11-lessons-and-roadmap.md)).

---

**Next:** [Documentation Hub](README.md) · [Development Journey](01-journey.md)  
**Related code:** [main.py](../main.py) · [netdiag.py](../netdiag.py) · [build.py](../build.py) · [tests/test_localdrop.py](../tests/test_localdrop.py)
