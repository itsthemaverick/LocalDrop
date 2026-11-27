# LocalDrop

Two-way file transfer between your phone and computer over your local Wi-Fi or mobile hotspot—no internet connection, cloud account, or companion mobile app required.

Built by **[github.com/itsthemaverick](https://github.com/itsthemaverick)**.

---

## Product Overview

| Desktop App (`PyQt5` + Embedded `Flask`) | Mobile Browser Interface (`No Internet Required`) |
|---|---|
| ![LocalDrop desktop window showing storage destination, Send to Phone queue, Received Files feed, and QR code](docs/assets/screenshots/desktop-main-window.png) | ![LocalDrop mobile homepage on Android without internet access](docs/assets/screenshots/mobile-homepage.jpg) |

> See [docs/assets/demos/localdrop-workflow.gif](docs/assets/demos/localdrop-workflow.gif) for the end-to-end transfer workflow.

---

## The Problem

Moving photos, PDFs, or documents between a phone and a Windows or Linux computer often falls back to USB cables, email attachments, or cloud drives that require internet access and upload personal files to external servers. LocalDrop runs a temporary HTTP server directly on your PC so devices on the same local network or phone hotspot can exchange files peer-to-peer.

---

## Key Features

- **Two-way transfers:** Send files from phone to PC (**Send to PC**) and share selected documents from PC to phone (**Send to Phone** / **Receive from PC**).
- **Zero mobile install:** Scan the desktop QR code with any phone camera/browser to open the web interface.
- **No internet required:** Works over a private router or a phone mobile hotspot with cellular data/internet off.
- **Smart IPv4 selection (`netdiag.py`):** Ranks physical Wi-Fi and Windows Mobile Hotspot (`192.168.137.1`) adapters ahead of WSL, Hyper-V, VirtualBox, Docker, and VPN interfaces, with an in-app **Address** dropdown.
- **Built-in firewall & connection diagnostics:** Detects Windows *Public* network profiles lacking allow rules, provides a one-click UAC **Allow on this network** action, displays `ufw`/`firewalld` hints on Linux, records **Last request seen**, and includes a **Test connection** self-check.
- **Defensive upload handling:** 160-bit per-launch token, private/local IP filtering, optional per-device **Allow / Block** prompt, Unicode-safe filename sanitisation, executable extension blocking, `50 MiB` free-space guard, and atomic `.part` + `os.replace` writes.

---

## How It Works

1. On launch, LocalDrop starts a threaded `Flask`/`Werkzeug` server bound to `0.0.0.0` (first free port in `5000`–`5019`) and generates a fresh 160-bit `TOKEN`.
2. `netdiag.py` probes active IPv4 interfaces and encodes `http://<lan-ip>:<port>/?token=<TOKEN>` as a QR code in the PyQt5 window.
3. The phone loads the responsive HTML/CSS/JS app directly from the PC, uploads files via `multipart/form-data` with live `XMLHttpRequest` progress, or polls `/shared/<token>` to download files queued from the desktop.

---

## Three-Step Quick Start

1. **Open LocalDrop** on your PC (choose a destination folder if you want something other than `Desktop/LocalDrop`).
2. **Connect your phone** to the same Wi-Fi network or mobile hotspot and **scan the QR code**.
3. **Transfer files:** Pick files on your phone and tap **Send to PC**, or drag files into **Send to Phone** on the desktop and download them from the **Receive from PC** tab.

---

## Installation

### Windows (Packaged Build or Source)

- **Windows Installer (`release/LocalDrop-Setup-0.4.0.exe`):** Built with Inno Setup (`build/localdrop.iss`). Installs to Program Files, creates Start Menu shortcuts, and offers **"Also allow on Public networks (needed for most phone hotspots)"** (checked by default) to configure Windows Firewall via `netsh`. *(Note: `LocalDrop.exe` is unsigned, so Windows SmartScreen may require **More info → Run anyway**; end-to-end installer wizard execution is tracked in [docs/open-items.md](docs/open-items.md).)*
- **Windows Portable (`release/LocalDrop-0.4.0-windows-portable.zip`):** Extract and run `LocalDrop.exe` without installing.
- **Run from source:**
  ```powershell
  pip install -r requirements.txt
  python main.py
  ```

### Linux (Source & Build Pipeline — Unverified Runtime)

[build.py](build.py) and [.github/workflows/build.yml](.github/workflows/build.yml) include Linux packaging targets (`LocalDrop-<ver>-linux-<arch>.tar.gz` with `install.sh`, and `LocalDrop-<ver>-<arch>.AppImage`), and [netdiag.py](netdiag.py) checks `ufw` / `firewalld` (`5000:5019/tcp`). However, **Linux execution and Linux packaging have not yet been tested on a physical Linux system** (see [docs/07-build-and-packaging.md](docs/07-build-and-packaging.md) and [docs/open-items.md](docs/open-items.md)).

### Building Locally

```powershell
pip install -r requirements-build.txt
python build.py
```

---

## Screenshots & Demo

| File Selection on Mobile | Upload Progress & Confirmation | Desktop Received Activity |
|---|---|---|
| ![Mobile file selection](docs/assets/screenshots/mobile-file-selection.png) | ![Mobile upload success](docs/assets/screenshots/mobile-upload-success.png) | ![Desktop received files list](docs/assets/screenshots/desktop-file-received.png) |

Full UI breakdown and screenshot gallery: **[docs/06-ui-and-design-system.md](docs/06-ui-and-design-system.md)**.

---

## Architecture & Technology Stack

```text
Phone Browser (HTML/CSS/JS) ──HTTP/TCP (5000-5019)──▶ Flask + Werkzeug Thread ──▶ UploadSignals ──▶ PyQt5 GUI
                                                               │
                                                               └──▶ netdiag.py (IP Ranking & Firewall Diagnostics)
```

- **Backend & Desktop:** Python `3.12`, `PyQt5`, `Flask`, `Werkzeug`, `qrcode[pil]`, `Pillow`
- **Frontend:** Vanilla HTML5, CSS3, JavaScript (`XMLHttpRequest`, `FormData`, `fetch`)
- **Packaging & CI:** `PyInstaller` (one-dir `--windowed`), `Inno Setup`, GitHub Actions (`build.yml`)
- **Testing & Benchmarking:** `unittest` (`20` tests in [tests/test_localdrop.py](tests/test_localdrop.py)) and [scripts/benchmark.py](scripts/benchmark.py)

---

## Security & Privacy Considerations

- **No cloud relay:** Files stay on your local network and are never uploaded to external servers.
- **Access controls:** Private/local IP check (`is_local_client`), 160-bit per-launch token (`secrets.compare_digest`), interactive per-IP device approval (`DeviceApprovals`), `safe_filename()` path sanitisation, 24 blocked executable/script extensions (`BLOCKED_EXTENSIONS`), and atomic `.part` + `os.replace` writes.
- **Important limitation — plain HTTP:** Traffic is **not** encrypted with HTTPS/TLS. Use LocalDrop only on trusted home Wi-Fi or your own mobile hotspot, never on untrusted public Wi-Fi. Full threat model: **[docs/05-security.md](docs/05-security.md)**.

---

## Documentation

Start at **[docs/README.md](docs/README.md)** or jump directly to:

- **[Two-Minute Recruiter & Portfolio Summary](docs/00-recruiter-summary.md)**
- **[The Development Journey (`v0.0` → `v0.4.0`)](docs/01-journey.md)**
- **[Networking Fundamentals Behind LocalDrop](docs/02-networking-fundamentals.md)**
- **[Engineering Design Decisions](docs/03-design-decisions.md)**
- **[System Architecture & Diagrams](docs/04-architecture.md)**
- **[Security & Threat Model](docs/05-security.md)**
- **[Build & Packaging](docs/07-build-and-packaging.md)**
- **[CI/CD & Releases](docs/08-ci-cd-and-releases.md)**
- **[Testing & Benchmarks](docs/09-testing.md)**
- **[Troubleshooting Guide](docs/10-troubleshooting.md)**
- **[Lessons Learned & Roadmap](docs/11-lessons-and-roadmap.md)**
- **[Open Items & Verification Gaps](docs/open-items.md)**

---

## Contributing & Verification

```powershell
# Run automated unit and integration tests
python -m unittest discover -s tests -v

# Run local loopback HTTP upload/download throughput benchmark
python scripts/benchmark.py --sizes-mb 1 10 50 --reps 3
```

Issues and pull requests are welcome at [github.com/itsthemaverick/LocalDrop](https://github.com/itsthemaverick/LocalDrop). Check [docs/open-items.md](docs/open-items.md) for current verification priorities.

---

## License

PyQt5 is licensed under the GPL, so LocalDrop is released under the **[GNU General Public License v3.0 (GPLv3)](LICENSE)**.
