# Glossary

Concise definitions for the networking, desktop, web, security, and packaging terms used across LocalDrop's codebase and documentation.

- **AP / Client Isolation:** A Wi-Fi access point security setting that blocks connected wireless devices from communicating directly with each other on the local subnet.
- **AppImage:** A single-file Linux application bundle format that mounts or extracts its internal `AppDir` and runs `AppRun` without distribution-specific package installation.
- **ARP (Address Resolution Protocol, RFC 826):** A local-network protocol that resolves an IPv4 address to the target device's Layer-2 MAC hardware address.
- **Atomic File Replace (`os.replace`):** An OS filesystem operation that swaps a completed temporary file (`.part`) onto its final path in one indivisible directory update, avoiding half-written destination files.
- **CGNAT / Shared Address Space (RFC 6598):** The `100.64.0.0/10` IPv4 range reserved for carrier-grade NAT and commonly used by overlay mesh VPNs such as Tailscale.
- **CIDR (Classless Inter-Domain Routing):** Notation such as `192.168.137.0/24` that denotes an IPv4 network prefix length and subnet boundary.
- **Constant-Time Comparison (`secrets.compare_digest`):** A string/byte comparison that runs in fixed time regardless of where characters differ, preventing timing side-channel attacks on secret tokens.
- **CSPRNG (Cryptographically Secure Pseudo-Random Number Generator):** Python's `secrets` module source used to generate LocalDrop's 160-bit session `TOKEN` and `file_id` values.
- **DHCP (Dynamic Host Configuration Protocol, RFC 2131):** The protocol routers and phone hotspots use to automatically lease IPv4 addresses, subnet masks, and gateways to joining devices.
- **Flask:** A lightweight Python WSGI web framework used in LocalDrop to serve `templates/index.html` and expose `/upload`, `/shared`, and `/download` endpoints.
- **HiDPI Scaling:** Qt attributes (`AA_EnableHighDpiScaling`, `AA_UseHighDpiPixmaps`) that prevent blurred text and pixel graphics on high-resolution displays.
- **HTTP (Hypertext Transfer Protocol, RFC 9110):** The application-layer request/response protocol used between the phone's browser and LocalDrop's embedded server.
- **IEEE 802.11:** The family of wireless LAN (Wi-Fi) physical and MAC-layer standards used by home routers and phone hotspots.
- **Inno Setup:** A Windows installer compiler (`ISCC.exe`) used via `build/localdrop.iss` to package `dist/LocalDrop` into `LocalDrop-Setup-<ver>.exe`.
- **Link-Local Address (RFC 3927):** An auto-configured `169.254.0.0/16` IPv4 address assigned when DHCP fails; filtered out of server advertisement candidates by `netdiag.py`.
- **Loopback (`127.0.0.1`):** A virtual local interface (`127.0.0.0/8`) that routes traffic strictly inside the same host machine, used for self-testing and local benchmarking.
- **mDNS (Multicast DNS, RFC 6762):** Zero-configuration local hostname discovery (`*.local`); not currently implemented in LocalDrop (proposed as a future enhancement).
- **`multipart/form-data` (RFC 7578):** The HTTP request encoding used by browsers and `FormData` to stream one or more files plus metadata boundaries in a single `POST`.
- **Private IPv4 (RFC 1918):** Non-internet-routable IPv4 ranges (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) used on home Wi-Fi networks and phone hotspots.
- **PyInstaller:** A Python freezing tool that bundles Python, dependencies, Qt DLLs, and data files (`templates/`, `assets/`) into a standalone executable directory (`dist/LocalDrop/`).
- **PyQt5:** Python bindings for the Qt5 cross-platform GUI framework, providing `LocalDropWindow`, `QFileDialog`, `QMessageBox`, `QSystemTrayIcon`, and `pyqtSignal`.
- **QR Code:** A 2D matrix barcode encoding LocalDrop's `http://<ip>:<port>/?token=<TOKEN>` URL so the phone can connect without manual typing.
- **Signal / Slot (`pyqtSignal`):** Qt's thread-safe observer mechanism used by `UploadSignals` to pass events from background HTTP/probe threads to the main GUI thread.
- **SmartScreen:** Microsoft Windows Defender reputation check that warns users when launching unsigned executables downloaded or newly created on Windows.
- **Socket (`0.0.0.0`):** An OS networking endpoint; binding `0.0.0.0` listens on all active IPv4 network interfaces simultaneously.
- **`sys._MEIPASS`:** The runtime directory attribute set by PyInstaller so `resource_path()` can locate bundled templates and icons inside frozen builds.
- **TCP (Transmission Control Protocol, RFC 9293):** A connection-oriented transport protocol providing reliable, ordered, congestion-controlled byte delivery over IP.
- **Werkzeug:** Flask's underlying WSGI library; its `make_server(..., threaded=True)` runs LocalDrop's multi-threaded HTTP server inside a daemon thread.
- **Windows Network Profile:** Windows firewall classification (`Public`, `Private`, or `DomainAuthenticated`) assigned per network connection; new hotspots often default to `Public`.

---

**Next:** [Documentation Hub](README.md) · [Open Items](open-items.md)
