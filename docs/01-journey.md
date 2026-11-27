# The Development Journey: From Local-Network Experiments to Shipped Software

This document tells the first-person story of how LocalDrop evolved from basic hotspot connectivity experiments into a packaged desktop and mobile file-transfer application. Every milestone and debugging detail comes strictly from the author's verified account and the repository's Git history.

---

## 1. The Starting Problem

I knew tools offering AirDrop-style local file transfers already existed, and I wanted that convenience between my own phone and Windows computers. Rather than relying on an existing third-party service or routing personal files through cloud storage, I decided to build my own solution.

The core idea was straightforward: my computer would host a local HTTP server, display a QR code, and let my Android phone scan it to open a browser page. From there, I could pick files on the phone and send them directly to the computer without requiring an internet connection.

---

## 2. Early Networking Experiments

Before writing LocalDrop, I experimented with connecting a Windows 10 desktop and a Windows 10 laptop through my Oppo A17's mobile hotspot. I explored how IP addresses were assigned on that hotspot, used `ping` to verify reachability between the two computers, and tested Windows file sharing and SMB permissions.

Those experiments gave me concrete proof of an important concept: two devices on the same hotspot or local network can communicate directly even when internet access is unavailable. LocalDrop grew directly out of that realization.

---

## 3. Starting Knowledge and Learning Curve

I came into the project with an existing programming background, including Python and foundational HTML, CSS, and JavaScript, but little practical experience building networked desktop applications:

- **Networking:** I understood basic concepts, and had to build hands-on knowledge of IPv4 addressing, local connectivity, ports, sockets, firewalls, and client-server communication.
- **Python & Flask:** I knew Python syntax, but had to learn how to structure a continuously running embedded HTTP server that serves templates and parses `multipart/form-data` uploads.
- **PyQt5:** Desktop GUI development was a new area—especially running a background web server without freezing the window and updating Qt widgets safely from server events.

I used AI assistants and technical documentation as development aids when exploring unfamiliar APIs, evaluating implementation options, and diagnosing errors. Throughout the project, I defined the workflow, chose the architecture, integrated the desktop and browser layers, ran the networking tests, and verified real transfers on my hardware—treating tools as aids rather than substitutes for understanding and testing the system.

---

## 4. Debugging Across the Frontend/Backend Boundary (`v0.0`)

One of the most instructive bugs happened during the very first working upload prototype (`AirDrop_v0.0`). When I tested sending a file from the browser, the Flask backend received the upload and saved it into the `received/` folder on disk, yet the webpage still displayed an error message.

The problem was neither the hotspot connection nor the Flask route—it was a mismatch in how the browser JavaScript read the JSON response. The server returned `{"status": "success", "files": saved}`, while the original [templates/index.html](../../AirDrop_v0.0/templates/index.html) attempted to format `"successfully uploaded" + result.file.json(",")` (both the wrong property name `file` instead of `files` and `.json` instead of `.join`). That threw a JavaScript `TypeError` inside the `try/catch` block after the server had already saved the file.

In commit `1dc19a4`, I fixed the response handling to parse `result.files` safely and format `uploadedFiles.join(", ")`. Verifying the actual saved file on disk taught me an essential debugging rule: a working backend does not guarantee the frontend is interpreting its response correctly.

---

## 5. Evolution Through Versions

LocalDrop progressed through five distinct stages in Git history (`v0.0` through `v0.4`):

| Version / Tag | Key Changes Verified in Git History |
|---|---|
| **`v0.0`** (`AirDrop_v0.0`) | CLI Flask prototype (`app.py`), random 128-bit URL token, QR code PNG opened via `webbrowser`, `werkzeug.utils.secure_filename`, and the frontend `uploadedFiles.join(", ")` fix (`1dc19a4`). |
| **`v0.1`** (`AirDrop_v0.1`) | Replaced the terminal-only script with a PyQt5 desktop GUI (`main.py`), embedded Werkzeug `make_server` thread, folder picker, and `run_windows.bat` / `run_linux.sh` launchers. |
| **`v0.2`** (`LocalDrop_v0.2`) | Rebranded from AirDrop to **LocalDrop** (`8eb1f84`), introduced the dark two-column desktop UI, live received-files list (`UploadSignals`), system tray alerts, and drag-and-drop mobile upload with XHR progress bar (`d6ec9fa`). |
| **`v0.3`** (`LocalDrop_v0.3`, `APP_VERSION = "1.2.1"`) | Added [netdiag.py](../netdiag.py) for multi-adapter IPv4 ranking (preferring physical Wi-Fi and Windows Mobile Hotspot `192.168.137.1` over virtual/VPN adapters) and Windows/Linux firewall inspection; added `DeviceApprovals`, `BLOCKED_EXTENSIONS`, atomic `.part` + `os.replace` writes, [build.py](../build.py) (PyInstaller + Inno Setup + Linux `.tar.gz`/AppImage), GitHub Actions CI ([build.yml](../.github/workflows/build.yml)), and [tests/test_localdrop.py](../tests/test_localdrop.py). |
| **`v0.4`** (`LocalDrop_v0.4`, `APP_VERSION = "0.4.0"`) | Expanded LocalDrop to two-way transfers: added `SharedFiles`, `/shared/<token>`, `/download/<token>/<file_id>`, the **03 / SEND TO PHONE** desktop panel with drag-and-drop, and the mobile **Receive from PC** tab with 3.5-second live polling. |

### A Note on Version Numbering
Early stages used informal prototype labels (`v0.0`, `v0.1`, `V1` / `V1.1` in `v0.2`), shifted to `1.2.0`/`1.2.1` in `v0.3`, and then moved to `0.4.0` in `v0.4` to align with the `v0.4` tag. Looking back, maintaining one consistent semantic-versioning scheme from the beginning would have made releases cleaner.

---

## 6. Packaging and Preparing for Distribution

Turning Python scripts into standalone software meant freezing `main.py`, `netdiag.py`, `templates/index.html`, and `assets/` with PyInstaller (`--windowed`, one-dir) via [build.py](../build.py) and creating a Windows installer (`LocalDrop-Setup-0.4.0.exe`) with Inno Setup (`build/localdrop.iss`). The installer script configures Start Menu shortcuts, an optional desktop shortcut, and idempotent Windows Firewall rules (including the Public-network option needed by most phone hotspots).

While the Windows executable and installer have been built—and launching the packaged `LocalDrop.exe` has been verified—end-to-end installer wizard operations (shortcuts, UAC firewall rule creation, SmartScreen, and uninstallation), Linux builds, and GitHub Actions/Release publishing remain to be verified on target environments (tracked in [open-items.md](open-items.md)).

---

## 7. What This Project Represents

LocalDrop marks the transition from writing standalone scripts to shipping a multi-layer desktop and browser application: combining local-network discovery, embedded HTTP file handling, cross-thread GUI synchronization, security controls, automated tests, and OS packaging into one cohesive product.

---

**Next:** [Lessons Learned & Roadmap](11-lessons-and-roadmap.md) · [Recruiter Summary](00-recruiter-summary.md)  
**Related code:** [main.py](../main.py) · [netdiag.py](../netdiag.py) · [CHANGELOG.md](../CHANGELOG.md)
