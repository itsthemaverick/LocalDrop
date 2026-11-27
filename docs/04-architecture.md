# System Architecture

This document describes LocalDrop's runtime structure, component boundaries, thread synchronization, file-write strategy, and packaged resource loading. Every diagram and flow maps directly to [main.py](../main.py), [netdiag.py](../netdiag.py), and [templates/index.html](../templates/index.html).

---

## 1. System Context Diagram

```mermaid
flowchart LR
    Phone["Phone Browser (Android / iOS)"]
    LAN["Local Wi-Fi or Phone Hotspot (IPv4 Subnet)"]
    Desktop["LocalDrop Desktop App (PyQt5 + Flask/Werkzeug)"]
    Storage["PC Receiving Folder and Shared Files"]
    OSNet["OS Network & Firewall APIs (PowerShell / netsh / ip / ufw)"]

    Phone <-- "HTTP over TCP (Ports 5000-5019)" --> LAN
    LAN <-- "Bind 0.0.0.0" --> Desktop
    Desktop -- "Write .part + os.replace / Read Shared" --> Storage
    Desktop -- "Probe IPs & Firewall State" --> OSNet
```

---

## 2. Component Architecture

LocalDrop is structured into three primary modules plus the packaged browser template:

```mermaid
flowchart TD
    subgraph Desktop["main.py — Desktop UI & Embedded Web Server"]
        UI["LocalDropWindow (PyQt5 QWidget + QRWidget + QSystemTrayIcon)"]
        Bridge["UploadSignals (PyQt5 QObject Signal Bridge)"]
        FlaskApp["Flask App & Routes (/, /upload, /shared, /download)"]
        Server["Werkzeug Threaded WSGI Server (make_server)"]
        Approvals["DeviceApprovals (Lock + threading.Event)"]
        Shared["SharedFiles (Lock + file_id map)"]
        Tracker["RequestTracker (Last IP / Time / Outcome)"]
    end

    subgraph NetDiag["netdiag.py — Network & Firewall Diagnostics"]
        Probe["probe_environment / rank_ipv4_candidates"]
        Firewall["parse_windows_network_state / allow_firewall_windows_elevated"]
        SelfTest["run_connection_self_test"]
    end

    subgraph WebUI["templates/index.html — Mobile Web App"]
        SendTab["Send to PC Tab (FormData + XHR Progress)"]
        RecvTab["Receive from PC Tab (3.5s fetch Polling)"]
    end

    UI -- "Starts & stops" --> Server
    Server -- "Dispatches WSGI requests" --> FlaskApp
    FlaskApp --> Approvals
    FlaskApp --> Shared
    FlaskApp --> Tracker
    FlaskApp -- "Emits Qt signals" --> Bridge
    Bridge -- "Queued main-thread slots" --> UI
    UI -- "Background probe & self-test" --> Probe
    UI --> Firewall
    UI --> SelfTest
    FlaskApp -- "Renders with TOKEN" --> WebUI
```

### Core Responsibilities
- **GUI & lifecycle (`LocalDropWindow` in [main.py](../main.py#L818-L1457)):** Renders the 4-panel desktop interface (`01 / STORAGE DESTINATION`, `02 / CONNECT YOUR DEVICE`, `03 / SEND TO PHONE`, `04 / RECEIVED FILES`), draws the scalable QR code (`QRWidget`), hosts the system tray icon, manages `settings.json`, and shuts down Werkzeug cleanly on `closeEvent`.
- **HTTP server & security gates ([main.py](../main.py#L140-L532)):** Generates a 160-bit `TOKEN` and `SELF_TEST_NONCE`, binds `0.0.0.0` on ports `5000..5019` (falling back to OS port `0`), enforces `is_local_client` on every request, checks `authorized(token)` and `DeviceApprovals`, and serves/receives files.
- **Diagnostics ([netdiag.py](../netdiag.py)):** Ranks physical Wi-Fi and Windows Mobile Hotspot (`192.168.137.0/24`) adapters ahead of virtual/VPN interfaces, inspects Windows Network Profiles and `HNetCfg.FwPolicy2` rules (or Linux `ufw`/`firewalld`), invokes UAC elevation when requested, and runs the loopback + LAN self-test.
- **Mobile SPA ([templates/index.html](../templates/index.html)):** Single self-contained HTML/CSS/JS template with **Send to PC** (drag-and-drop + `XMLHttpRequest` progress bar) and **Receive from PC** (`fetch('/shared/' + tokenParam)` every 3.5 seconds when visible).

---

## 3. Upload & Download Sequence Diagrams

### Phone-to-PC Upload Flow

```mermaid
sequenceDiagram
    participant Phone as Phone Browser
    participant Flask as Flask / Werkzeug Thread
    participant Gate as Security & DeviceApprovals
    participant Disk as Storage (receive_dir)
    participant Qt as LocalDropWindow (Qt Main Thread)

    Phone->>Flask: GET /?token=TOKEN
    Flask->>Gate: before_request -> is_local_client(remote_addr)
    Gate-->>Flask: Allowed (RFC 1918 / Loopback / Link-Local / CGNAT)
    Flask-->>Phone: 200 OK (index.html with TOKEN)

    Phone->>Flask: POST /upload/TOKEN (multipart/form-data)
    Flask->>Gate: authorized(token)
    Flask->>Gate: approvals.check(remote_addr)
    alt New client IP and approval enabled
        Gate->>Qt: approval_requested.emit(ip)
        Gate->>Gate: event.wait(timeout=90s)
        Qt->>Qt: QMessageBox (Allow / Block)
        Qt->>Gate: approvals.resolve(ip, allowed)
    end
    Flask->>Disk: Check free bytes > content_length + 50 MiB
    loop For each file in request.files
        Flask->>Flask: safe_filename() & is_blocked()
        Flask->>Disk: reserve_destination() via open(..., "xb")
        Flask->>Disk: Save to <name>.part then os.replace(part, final)
        Flask->>Qt: upload_signals.received.emit(final.name)
    end
    Flask-->>Phone: 200 JSON {status, files, skipped, failed}
    Qt->>Qt: Prepend to 04 / RECEIVED FILES & tray notification
```

### PC-to-Phone Download Flow

```mermaid
sequenceDiagram
    participant Owner as Desktop User
    participant Qt as LocalDropWindow
    participant Shared as SharedFiles Registry
    participant Flask as Flask / Werkzeug Thread
    participant Phone as Phone Browser

    Owner->>Qt: Click "Add files to send" or drop files
    Qt->>Shared: shared_files.add(paths) -> assigns random file_id
    loop Every 3.5s while tab visible
        Phone->>Flask: GET /shared/TOKEN
        Flask->>Shared: to_public_list() (prunes missing files)
        Flask-->>Phone: JSON {files: [{id, name, size, size_label}]}
    end
    Phone->>Flask: GET /download/TOKEN/file_id
    Flask->>Shared: shared_files.get(file_id)
    Flask->>Qt: upload_signals.sent.emit(item.name)
    Flask-->>Phone: send_file(path, as_attachment=True)
```

---

## 4. Threading Model & Desktop/Server Interaction

PyQt5 requires all widget updates to happen on the main GUI thread, while Werkzeug handles HTTP I/O on daemon worker threads.

```mermaid
flowchart LR
    subgraph MainThread["Qt Main Thread (qt_app.exec_)"]
        GUI["LocalDropWindow Slots"]
        Modal["QMessageBox Approval Dialog"]
    end

    subgraph ServerThreads["Werkzeug Daemon Threads"]
        HTTP["serve_forever() + Per-Request Threads"]
    end

    subgraph WorkerThreads["Short-Lived Daemon Threads"]
        Env["refresh_environment() -> netdiag.probe_environment()"]
        Self["run_self_test() -> netdiag.run_connection_self_test()"]
    end

    HTTP -- "UploadSignals (received, sent, approval_requested, request_seen, server_error)" --> GUI
    GUI -- "QMessageBox result -> approvals.resolve(ip, bool)" --> HTTP
    Env -- "env_probed.emit(candidates, fw_status)" --> GUI
    Self -- "self_test_done.emit(SelfTestResult)" --> GUI
```

- **Shared mutable state protection:**
  - `SharedFiles._lock` ([main.py](../main.py#L183)) guards `_items` during desktop add/remove/clear and Flask list/download reads.
  - `RequestTracker._lock` ([main.py](../main.py#L269)) guards `last_ip`, `last_time`, and `last_outcome`.
  - `DeviceApprovals._lock` + `threading.Event` ([main.py](../main.py#L295-L329)) coordinates concurrent requests from the same client IP so only one approval dialog opens per IP, and `closeEvent` calls `approvals.release_all()` ([main.py](../main.py#L1453)) to unblock waiting threads on exit.

---

## 5. Configuration, Logs, and Data Paths by OS

| Item | Windows | Linux | macOS (Code Path Present) | Source |
|---|---|---|---|---|
| **Config & log dir (`CONFIG_DIR`)** | `%APPDATA%\LocalDrop` | `$XDG_CONFIG_HOME/LocalDrop` or `~/.config/LocalDrop` | `~/Library/Application Support/LocalDrop` | [`config_dir()`](../main.py#L67-L74) |
| **Persisted settings** | `<CONFIG_DIR>/settings.json` (`receive_dir`, `require_approval`) | `<CONFIG_DIR>/settings.json` | `<CONFIG_DIR>/settings.json` | [`load_settings()` / `save_settings()`](../main.py#L81-L95) |
| **Log file** | `<CONFIG_DIR>/localdrop.log` (`WARNING`+) | `<CONFIG_DIR>/localdrop.log` | `<CONFIG_DIR>/localdrop.log` | [`setup_logging()`](../main.py#L98-L109) |
| **Default receiving folder** | `<DesktopLocation>/LocalDrop` (falls back to `~/LocalDrop`, then `cwd`) | `<DesktopLocation>/LocalDrop` | `<DesktopLocation>/LocalDrop` | [`default_receive_dir()` / `resolve_receive_dir()`](../main.py#L112-L133) |

---

## 6. File-Write Strategy & Error Handling

### Atomic Reservation and Staging (`upload()`)
1. Check `folder.mkdir(parents=True, exist_ok=True)` and `shutil.disk_usage(folder).free`; if `OSError`, return `500`.
2. Compare `request.content_length or 0` against `free - MIN_FREE_BYTES` (`50 MiB`); if insufficient, return `507`.
3. For each uploaded part with a non-empty filename:
   - Normalize and sanitize via `safe_filename()`.
   - Skip and record in `skipped` if `is_blocked(name)` is true.
   - Call `reserve_destination(folder, name)` ([main.py](../main.py#L381-L394)), which atomically opens the target file with mode `"xb"` (`photo.jpg`, then `photo_1.jpg`, `photo_2.jpg`, ...).
   - Stream payload into `<final>.part` (`uploaded_file.save(part)`), then atomically swap via `os.replace(part, final)`.
   - On any exception (`except BaseException`), unlink both `part` and `final` so partial files or zero-byte placeholders are not left behind ([main.py](../main.py#L480-L483)).

### Error Handling & Windowed Mode Safety
- At import time ([main.py](../main.py#L22-L25)), if `sys.stdout` or `sys.stderr` is `None` (true in PyInstaller `--windowed` GUI builds on Windows), they are redirected to `os.devnull` to prevent crashes on accidental writes.
- Missing `templates/index.html` or port-bind failures emit `server_error`, update the header pill to `● SERVER ERROR`, display the alert banner, and log to `localdrop.log`.

---

## 7. Resource Loading in Packaged Builds

[`resource_path()`](../main.py#L61-L64) resolves bundled files uniformly whether running from source or inside a PyInstaller bundle:

```python
def resource_path(relative: str) -> Path:
    """Locate bundled files both from source and from a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative
```

- **From source:** `sys._MEIPASS` is absent, so `base` resolves to the directory containing `main.py`.
- **In PyInstaller one-dir (`dist/LocalDrop/`):** PyInstaller sets `sys._MEIPASS` to `dist/LocalDrop/_internal/`, where `--add-data` places `templates/index.html` and `assets/icon.png` / `icon.ico`.

---

**Next:** [Security & Threat Model](05-security.md) · [Build & Packaging](07-build-and-packaging.md)  
**Related code:** [main.py](../main.py) · [netdiag.py](../netdiag.py) · [templates/index.html](../templates/index.html)
