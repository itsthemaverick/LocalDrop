# Testing and Quality

This document covers LocalDrop's automated unit/integration test suite, how to run tests and local loopback benchmarks, what has been verified manually, and which test scenarios remain uncovered.

---

## 1. Automated Test Suite (`tests/test_localdrop.py`)

[tests/test_localdrop.py](../tests/test_localdrop.py) uses Python's standard `unittest` module and supports both full PyQt5 environments (using `QT_QPA_PLATFORM=offscreen`) and headless environments without Qt (via `_install_qt_stub_if_missing()`).

### Running the Tests

```powershell
# From repository root (LocalDrop_v0.4)
python -m unittest discover -s tests -v
```

Latest observed run after final code edits: **20 tests passed in `0.813s`** (Windows 10, Python `3.12.4`, real PyQt5 `5.15.11` with `QT_QPA_PLATFORM=offscreen`).

### Test Coverage Inventory

| Test Class / Case | What It Verifies | Source |
|---|---|---|
| `TestAddressSelection` (2 tests) | Loopback/link-local/disconnected filtering, virtual/VPN deprioritization vs Wi-Fi, Windows Mobile Hotspot (`192.168.137.1`) detection | [test_localdrop.py](../tests/test_localdrop.py#L99-L130) |
| `TestFirewallParsing` (5 tests) | Single-object & numeric `NetworkCategory` parsing, Public profile without allow rule, Public+Private rule satisfaction, explicit Block rule detection, Linux `ufw`/`firewalld` hints | [test_localdrop.py](../tests/test_localdrop.py#L132-L197) |
| `TestSecurityAndFlask.test_is_local_client` | Private IPv4, loopback, link-local, CGNAT (`100.64.0.5`), IPv4-mapped IPv6 (`::ffff:...`) acceptance; public IP & invalid input rejection | [test_localdrop.py](../tests/test_localdrop.py#L212-L217) |
| `TestSecurityAndFlask.test_request_recording_without_token_leakage` | Records valid, bad-token, and blocked non-local requests in `RequestTracker`; ignores `X-LocalDrop-SelfTest`; confirms `TOKEN` never leaks into logs or tracker | [test_localdrop.py](../tests/test_localdrop.py#L218-L256) |
| `TestSecurityAndFlask.test_approval_flow` | Multi-threaded `DeviceApprovals.check()` + `resolve(..., True/False)` + session caching | [test_localdrop.py](../tests/test_localdrop.py#L257-L286) |
| `TestSecurityAndFlask.test_safe_filename_regression` | Traversal (`../../etc/passwd`), Windows illegal chars, reserved names (`CON.txt`), Unicode preservation (`café_résumé.pdf`), 200-byte UTF-8 stem truncation, fallback names | [test_localdrop.py](../tests/test_localdrop.py#L287-L298) |
| `TestSecurityAndFlask.test_blocked_extensions_regression_and_upload_api` | Case-insensitive `.EXE`/`.ps1` rejection via `POST /upload/<token>`, partial success alongside allowed `.txt` | [test_localdrop.py](../tests/test_localdrop.py#L299-L324) |
| `TestSecurityAndFlask.test_pc_to_phone_share_list_download_and_auth` | `SharedFiles.add()` deduplication, `/shared` and `/download` 403 on bad token, path non-disclosure, UI & footer attribution rendering, exact download bytes, stale file pruning & 404 | [test_localdrop.py](../tests/test_localdrop.py#L325-L377) |
| `TestSecurityAndFlask.test_window_fits_1366x768_when_qt_available` | Desktop `LocalDropWindow` minimum size fits `1366×728` with banners expanded; `SharedFiles` list/button state | [test_localdrop.py](../tests/test_localdrop.py#L378-L407) |
| `TestSecurityAndFlask.test_reserve_destination_unique_suffixing` | Atomic `"xb"` filename reservation generates `photo.jpg`, `photo_1.jpg`, `photo_2.jpg` | [test_localdrop.py](../tests/test_localdrop.py#L409-L416) |
| `TestSecurityAndFlask.test_upload_no_files_returns_400` | Missing `"files"` multipart key returns HTTP `400` | [test_localdrop.py](../tests/test_localdrop.py#L418-L426) |
| `TestSecurityAndFlask.test_upload_insufficient_disk_space_returns_507` | Mocked low free disk space triggers HTTP `507` (`MIN_FREE_BYTES` guard) | [test_localdrop.py](../tests/test_localdrop.py#L428-L438) |
| `TestSecurityAndFlask.test_upload_too_large_returns_413` | Exceeding `MAX_CONTENT_LENGTH` triggers HTTP `413` JSON handler | [test_localdrop.py](../tests/test_localdrop.py#L440-L451) |
| `TestSecurityAndFlask.test_device_approvals_release_all` | `release_all()` unblocks pending wait threads and returns `False` | [test_localdrop.py](../tests/test_localdrop.py#L453-L469) |
| `TestSecurityAndFlask.test_security_headers_present` | Confirms `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff` | [test_localdrop.py](../tests/test_localdrop.py#L471-L476) |

---

## 2. Reproducible Local Benchmark (`scripts/benchmark.py`)

[scripts/benchmark.py](../scripts/benchmark.py) starts LocalDrop's real Flask/Werkzeug server on `127.0.0.1` and transfers binary payloads over HTTP sockets to measure server + disk I/O throughput.

```powershell
python scripts/benchmark.py --sizes-mb 1 10 50 --reps 3
```

### Observed Benchmark Run (`2026-11-28T00:39:58+05:30`)
- **Environment:** Windows 10 (`10.0.19045`), AMD64, 4 CPUs, `15.9 GiB` RAM, Python `3.12.4`
- **Network type:** Loopback (`127.0.0.1`) — local TCP socket; excludes physical IEEE 802.11 Wi-Fi airtime and mobile browser overhead.

| Direction | Size (MiB) | Reps | Mean (s) | Median (s) | Mean MiB/s | Mean MB/s |
|---|---:|---:|---:|---:|---:|---:|
| `upload` | 1 | 3 | 0.0116 | 0.0116 | 86.16 | 90.34 |
| `download` | 1 | 3 | 0.0323 | 0.0074 | 30.92 | 32.43 |
| `upload` | 10 | 3 | 0.0595 | 0.0592 | 168.00 | 176.16 |
| `download` | 10 | 3 | 0.0472 | 0.0445 | 211.84 | 222.13 |
| `upload` | 50 | 3 | 0.2059 | 0.2037 | 242.83 | 254.63 |
| `download` | 50 | 3 | 0.2096 | 0.2066 | 238.58 | 250.17 |

**Important limitation:** Loopback throughput reflects Flask/Werkzeug + local disk (`os.urandom` + `.part` + `os.replace`) overhead only. Real-world phone-to-PC speeds are bounded by Wi-Fi link rate, signal strength, and phone storage/browser speed.

---

## 3. Manual Test Matrix (Verified vs. Unverified)

Only scenarios backed by direct author confirmation or observed evidence are marked **Verified**:

| OS / Platform | Network | Device / Client | Scope Tested | Result |
|---|---|---|---|---|
| Windows 10 (desktop & laptop) | Oppo A17 phone hotspot | Oppo A17 (Android) | `ping` connectivity & initial phone-to-PC file upload | **Verified** (author test) |
| Windows 10 | Phone hotspot (`10.254.127.x`, no internet) | Android mobile browser | QR connection, `Send to PC` tab, `Receive from PC` download of `pfp.jpg` (`700.9 KB`) | **Verified** ([PCSCR.png](../Screenshots/PCSCR.png), [MBSCR1.jpg](../Screenshots/MBSCR1.jpg), [MBSCR2.jpg](../Screenshots/MBSCR2.jpg)) |
| Windows 10 | Local host | Packaged `dist/LocalDrop/LocalDrop.exe` | Launch GUI window and bind `0.0.0.0:5000` | **Verified** (session smoke test) |
| Windows 10 | N/A | `LocalDrop-Setup-0.4.0.exe` | Full install wizard, Start Menu, firewall rule creation, SmartScreen, uninstall | **Unverified** (requires manual run) |
| Windows 10/11 | Phone hotspot | Physical phone | Large files (multi-GB), multi-file batches, interrupted uploads, simultaneous phones | **Unverified** |
| Linux (Ubuntu/Fedora/etc.) | Wi-Fi / hotspot | Source / `.tar.gz` / `.AppImage` | Runtime launch, Qt libs, `ufw`/`firewalld`, actual phone transfer | **Unverified** |

---

## 4. Coverage Gaps

- **No end-to-end browser UI test (Playwright/Selenium):** JavaScript upload progress, drag-and-drop file assignment, and 3.5-second `/shared` DOM updates in [templates/index.html](../templates/index.html) are not exercised by automated tests.
- **No live Windows PowerShell/UAC integration test:** `netdiag._query_windows_probe()` and `allow_firewall_windows_elevated()` rely on unit tests with mocked JSON payloads rather than live OS firewall mutation tests.
- **No concurrent multi-client upload stress test:** Concurrent calls to `reserve_destination` and `MIN_FREE_BYTES` checks are not stress-tested across parallel threads.

---

**Next:** [Troubleshooting](10-troubleshooting.md) · [Open Items](open-items.md)  
**Related code:** [tests/test_localdrop.py](../tests/test_localdrop.py) · [scripts/benchmark.py](../scripts/benchmark.py)
