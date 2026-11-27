# Engineering Design Decisions

This document records the architectural and product decisions behind LocalDrop, including the alternatives evaluated, the rationale grounded in the codebase, and the trade-offs that remain. Understanding these decisions explains why LocalDrop looks and behaves the way it does today and where future engineering effort would have the highest impact.

---

## ADR-01: Local Wi-Fi / Hotspot TCP over Bluetooth

- **Context:** Phone-to-PC transfers need to work without internet access or cables between Windows/Linux PCs and Android/iOS phones.
- **Options considered:**
  1. Bluetooth Classic (OBEX/RFCOMM) or BLE file transfer.
  2. Local IP networking over IEEE 802.11 Wi-Fi or a phone mobile hotspot.
- **Decision:** Use IP/TCP networking over a shared Wi-Fi network or phone hotspot.
- **Reasoning:** Wi-Fi provides substantially higher link bandwidth than Bluetooth, requires no OS-level Bluetooth pairing or platform-specific OBEX/RFCOMM drivers in Python, and exposes a standard socket interface (`AF_INET`, `SOCK_STREAM`) across Windows and Linux.
- **Consequences:** Both devices must share a reachable IPv4 subnet without client/AP isolation blocking peer-to-peer traffic.
- **Current limitations:** Public/hotel Wi-Fi networks with AP client isolation prevent direct device-to-device connections, requiring a phone hotspot or private router instead.

---

## ADR-02: Direct LAN Transfer vs. Cloud Relay

- **Context:** Many commercial transfer tools upload files to a remote server and download them on the destination device.
- **Options considered:**
  1. Cloud-backed relay server (requires internet, storage quotas, and server hosting).
  2. Direct peer-to-server HTTP transfer confined to the local network.
- **Decision:** Keep all traffic directly between the phone browser and the PC's local HTTP server (`restrict_to_local_network` in [main.py](../main.py#L412-L417)).
- **Reasoning:** Direct LAN transfer removes internet dependency, avoids third-party storage or privacy exposure, and eliminates cloud hosting costs.
- **Consequences:** Works in offline hotspot scenarios (verified in [MBSCR1.jpg](assets/screenshots/mobile-homepage.jpg) with "No internet connection").
- **Current limitations:** Devices cannot transfer files across different networks or remotely over the internet.

---

## ADR-03: Mobile Web Interface vs. Native Mobile App

- **Context:** Installing a companion Android/iOS app creates distribution friction, app-store review overhead, and dual-codebase maintenance.
- **Options considered:**
  1. Native Android (Kotlin) + iOS (Swift) companion apps.
  2. Single-page HTML/CSS/JavaScript web app served directly by Flask ([templates/index.html](../templates/index.html)).
- **Decision:** Serve a mobile-responsive web interface over HTTP, paired by scanning a QR code.
- **Reasoning:** Every modern smartphone already has a camera/QR scanner and a web browser capable of `<input type="file" multiple>`, `XMLHttpRequest` upload progress events, and `fetch()` polling. Zero mobile installation is required.
- **Consequences:** One frontend file ([templates/index.html](../templates/index.html)) serves Android, iOS, and desktop browsers uniformly.
- **Current limitations:** Subject to mobile browser quirks (e.g., HTTPS-Only mode rewriting `http://` to `https://`, or Android switching to cellular data when a hotspot lacks internet).

---

## ADR-04: Plain HTTP vs. HTTPS

- **Context:** LocalDrop serves a web UI and transfers files over a local Wi-Fi network using an embedded Werkzeug server.
- **Options considered:**
  1. Plain HTTP (`http://<lan-ip>:<port>/?token=<token>`).
  2. Self-signed HTTPS certificate generated per install/launch.
  3. Publicly trusted TLS certificate (impractical for arbitrary private RFC 1918 IP addresses without external DNS/CA infrastructure).
- **Decision:** Use plain HTTP for the current release, paired with a private-network client filter, per-launch token, and device approval prompt.
- **Reasoning:** Self-signed certificates trigger full-screen browser security warnings on mobile browsers that confuse non-technical users, and cannot be silently trusted across arbitrary phones without installing a custom root CA. Plain HTTP works immediately after scanning the QR code.
- **Consequences:** All payloads, headers, and the URL query token travel in cleartext over the local Wi-Fi link.
- **Current limitations:** Traffic is exposed to passive eavesdropping or active interception by another host on the same Wi-Fi network. LocalDrop explicitly documents that it should only be used on trusted private networks or personal hotspots.

---

## ADR-05: Embedded Flask + Werkzeug vs. Alternatives

- **Context:** The desktop application needs an embedded HTTP server capable of rendering an HTML template, handling large `multipart/form-data` uploads, and streaming files back to the phone.
- **Options considered:**
  1. Python's `http.server` (requires manual multipart parsing, routing, and security handling).
  2. `Flask` + Werkzeug's `make_server(..., threaded=True)` ([main.py](../main.py#L1148)).
  3. `FastAPI` + `uvicorn` (adds ASGI event-loop complexity alongside Qt's event loop).
- **Decision:** Use Flask with Werkzeug's threaded WSGI server (`make_server("0.0.0.0", port, app, threaded=True)`).
- **Reasoning:** Flask provides concise routing, `render_template`, `request.files`, `MAX_CONTENT_LENGTH` enforcement, and `send_file`, while `make_server` gives explicit lifecycle control (`serve_forever()`, `shutdown()`, `server_close()`) inside a background daemon thread.
- **Consequences:** Clean integration with PyQt5 and straightforward unit testing via `app.test_client()`.
- **Current limitations:** Werkzeug's built-in server is designed for development and moderate local concurrency rather than high-concurrency internet workloads; `make_server` logs requests containing URLs at `INFO` level unless suppressed (mitigated in `setup_logging()` at [main.py](../main.py#L98-L100)).

---

## ADR-06: PyQt5 Desktop GUI vs. CLI or Tkinter

- **Context:** The v0.0 prototype ([AirDrop_v0.0/app.py](../../AirDrop_v0.0/app.py)) ran in a terminal and opened the QR code as a static PNG in a browser. A real desktop product needed a persistent window, folder picker, live transfer list, and diagnostics.
- **Options considered:**
  1. Terminal CLI only.
  2. `Tkinter` (built into Python, dated styling and limited HiDPI/tray support).
  3. `PyQt5` desktop GUI (`LocalDropWindow` in [main.py](../main.py#L818)).
- **Decision:** Build the desktop interface with PyQt5 and exclude `tkinter` in [build.py](../build.py#L94).
- **Reasoning:** PyQt5 provides native folder/file dialogs (`QFileDialog`), HiDPI scaling, custom QSS styling matching the dark web UI, custom `QPainter` QR rendering (`QRWidget`), drag-and-drop (`dragEnterEvent`/`dropEvent`), and `QSystemTrayIcon` notifications.
- **Consequences:** Increases packaged bundle size (PyQt5 + Qt5 runtime DLLs) and requires GPLv3 license alignment because PyQt5 is GPL-licensed.
- **Current limitations:** Requires Qt platform libraries on Linux and makes headless testing require either `QT_QPA_PLATFORM=offscreen` or stubs ([tests/test_localdrop.py](../tests/test_localdrop.py#L22-L94)).

---

## ADR-07: QR Pairing + Per-Launch Token + Device Approval

- **Context:** Because the HTTP server binds `0.0.0.0`, anyone on the same LAN could reach the port if they guessed the IP and port.
- **Options considered:**
  1. Unauthenticated open LAN server.
  2. User-entered PIN/password on every connection.
  3. Random 160-bit token (`secrets.token_urlsafe(20)`) embedded in the QR code, plus interactive per-IP approval (`DeviceApprovals`).
- **Decision:** Combine an ephemeral per-launch URL token ([main.py](../main.py#L140)), constant-time verification (`secrets.compare_digest`), private-IP filtering (`is_local_client`), and an optional UI approval dialog (`approvals.check(ip)`).
- **Reasoning:** Scanning a QR code transfers a high-entropy token with zero typing, while `DeviceApprovals` ensures that even if someone on the LAN obtains the URL, uploads and downloads pause up to `APPROVAL_TIMEOUT = 90` seconds until the PC owner clicks **Allow**.
- **Consequences:** Simple one-scan pairing with defense-in-depth against casual LAN scanning.
- **Current limitations:** Passing the token in the URL (`/?token=...`, `/upload/<token>`, `/shared/<token>`) exposes it in browser history and local Wi-Fi traffic, and `TOKEN` does not rotate or expire while the app remains open. Approval is keyed by client IPv4 address rather than cryptographic device identity.

---

## ADR-08: Threading and Qt Signal Bridge (`UploadSignals`)

- **Context:** Flask/Werkzeug handles HTTP requests on worker threads, while PyQt5 widgets may only be mutated safely on the main Qt GUI thread.
- **Options considered:**
  1. Poll shared queues from the GUI via `QTimer`.
  2. Emit Qt `pyqtSignal` events from worker threads via a `QObject` bridge (`UploadSignals` in [main.py](../main.py#L148-L158)).
- **Decision:** Use `UploadSignals` for server-to-GUI notifications (`received`, `sent`, `approval_requested`, `request_seen`, `env_probed`, `self_test_done`, `server_error`) and `threading.Lock` / `threading.Event` for cross-thread synchronization (`DeviceApprovals`, `SharedFiles`, `RequestTracker`).
- **Reasoning:** Qt automatically queues signals emitted from non-GUI threads onto the main event loop, avoiding race conditions on widget state while allowing HTTP handler threads to block cleanly on `event.wait(timeout=90)` during device approval.
- **Consequences:** Responsive UI during long transfers, background network probes, and blocking approval prompts.
- **Current limitations:** If the PC owner ignores an approval dialog, the HTTP worker thread stays blocked for up to 90 seconds (and client XHR may wait until timeout).

---

## ADR-09: Receiving-Folder Selection and Atomic File Writes

- **Context:** Earlier prototypes saved into a relative `received/` folder and called `uploaded_file.save(destination)` directly using `werkzeug.utils.secure_filename`, which strips non-ASCII characters and leaves partial files if an upload aborts mid-stream.
- **Options considered:**
  1. Write directly to the final filename inside a fixed folder.
  2. Persist user-selected folder in `settings.json`, sanitize filenames while preserving Unicode (`safe_filename`), reserve unique names atomically (`"xb"`), and write via a `.part` staging file + `os.replace`.
- **Decision:** Implement configurable storage (`choose_folder` + `QStandardPaths.DesktopLocation` default), custom `safe_filename` ([main.py](../main.py#L362-L374)), `reserve_destination` ([main.py](../main.py#L381-L394)), and `.part` + `os.replace` ([main.py](../main.py#L475-L483)).
- **Reasoning:** Opening the target with `"xb"` (exclusive create) prevents parallel upload filename races, `.part` + `os.replace` ensures incomplete uploads are cleaned up on error instead of leaving corrupt files, and Unicode normalization (`NFC`) preserves non-English filenames while blocking path traversal, control characters, and Windows reserved device names (`CON`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`).
- **Consequences:** Safe concurrent uploads and reliable filename handling across Windows and Linux.
- **Current limitations:** A zero-byte placeholder file is created at `final` during reservation before `os.replace(part, final)` overwrites it, and there is no resumable chunk protocol if a transfer disconnects halfway through.

---

## ADR-10: Two-Way PC-to-Phone Sharing (`v0.4.0`)

- **Context:** Prior to v0.4, LocalDrop only supported Phone → PC uploads. Users also needed to send documents/files from PC to phone.
- **Options considered:**
  1. Expose an entire local directory for browsing (high security risk).
  2. Maintain an explicit opt-in in-memory allowlist (`SharedFiles` in [main.py](../main.py#L179-L259)) populated by file picker or drag-and-drop, identified by opaque random IDs (`secrets.token_urlsafe(8)`).
- **Decision:** Implement an explicit `SharedFiles` registry with `/shared/<token>` JSON listing and `/download/<token>/<file_id>` attachment download, plus a 3.5-second polling tab (`Receive from PC`) in [templates/index.html](../templates/index.html#L443-L505).
- **Reasoning:** Opaque random `file_id` values prevent exposing local filesystem paths (`/shared/<token>` never returns `item.path`) and ensure only explicitly dropped/picked files are downloadable. Polling every 3.5 seconds when the tab is visible (`!document.hidden`) avoids adding WebSocket/SSE complexity.
- **Consequences:** Zero-configuration two-way transfer while preserving PC filesystem privacy.
- **Current limitations:** Shared files live only in memory for the current session (not persisted across restarts), and `SharedFiles` does not apply `BLOCKED_EXTENSIONS` because the PC owner explicitly chooses what to share with their own phone.

---

## ADR-11: Packaging and Distribution (Windows & Linux)

- **Context:** Requiring end users to install Python, create virtual environments, and run `pip install` limits adoption to developers.
- **Options considered:**
  1. Keep `run_windows.bat` and `run_linux.sh` source launchers only (used in v0.1/v0.2).
  2. Freeze with PyInstaller (`--windowed`, one-dir) via [build.py](../build.py) and package OS-native installers (Inno Setup 6/7 `.exe` + portable `.zip` on Windows; `.tar.gz` + `install.sh` and `.AppImage` on Linux).
- **Decision:** Use PyInstaller one-dir mode + Inno Setup on Windows and `.tar.gz` / `AppImage` on Linux, automated by [build.py](../build.py) and [build.yml](../.github/workflows/build.yml).
- **Reasoning:** PyInstaller one-dir avoids per-launch temporary extraction overhead of `--onefile`, plays cleanly with Inno Setup (`Source: "{app}\*"`), and allows Inno Setup to configure Start Menu shortcuts and idempotent Windows Firewall rules (`netsh advfirewall`) for Private and Public profiles during installation.
- **Consequences:** Windows portable `.zip` and `LocalDrop-Setup-0.4.0.exe` are built and stored in `release/`.
- **Current limitations:** Binaries are unsigned (triggering Windows SmartScreen warnings). The Windows `.exe` launch has been verified locally, whereas end-to-end Inno Setup installation/uninstall and all Linux packaging/runtime targets remain unverified (see [open-items.md](open-items.md)).

---

**Next:** [System Architecture](04-architecture.md) · [Security & Threat Model](05-security.md)  
**Related code:** [main.py](../main.py) · [netdiag.py](../netdiag.py) · [build.py](../build.py) · [templates/index.html](../templates/index.html)
