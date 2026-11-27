# Security & Threat Model

This document defines LocalDrop's security model, maps every implemented control to its exact source location, and documents residual risks honestly. LocalDrop is designed for trusted private LANs and personal phone hotspots—it is **not** a hardened public-facing file server and does **not** encrypt traffic in transit.

---

## 1. Assets, Actors, and Trust Boundaries

### Assets to Protect
1. **PC filesystem integrity:** Prevent arbitrary path writes, file overwrites, or silent execution of dropped binaries/scripts in the receiving directory (`UPLOAD_FOLDER`).
2. **PC filesystem confidentiality:** Ensure a connected client cannot browse or read arbitrary files on the PC outside explicitly shared items (`SharedFiles`).
3. **Session authorization capability:** The per-launch `TOKEN` and per-session approved client IP set (`DeviceApprovals._approved`).
4. **Disk availability:** Prevent uploads from filling the target volume to 0 bytes.

### Actors
- **Owner (Trusted):** Operates the desktop GUI, selects `receive_dir` and `SharedFiles`, scans the QR code with their own phone, and responds to `DeviceApprovals` prompts.
- **Phone client (Semi-trusted / Verified per session):** Connects via the mobile browser using the QR URL.
- **Same-LAN peer (Untrusted):** Another device on the same Wi-Fi/hotspot that can reach TCP port `5000`–`5019` and sniff unencrypted Wi-Fi traffic if the network allows peer-to-peer visibility.
- **External/Internet host (Untrusted):** Traffic arriving from non-private, non-link-local, non-CGNAT IP addresses (e.g., if a user manually port-forwards their router).

### Trust Boundaries

```text
[Phone Browser] ──(1. Unencrypted HTTP over Wi-Fi/Hotspot)──▶ [OS Firewall + Flask before_request]
                                                                       │
                  (2. Local IP + Token + DeviceApprovals Gate) ◀───────┘
                                  │
                                  ▼
             [Upload Validation / SharedFiles Allowlist]
                                  │
                                  ▼
              [receive_dir (.part -> os.replace) / Read-Only File]
```

---

## 2. Attack Surface

LocalDrop binds `0.0.0.0` on the first available TCP port in `5000..5019` (or OS-assigned port `0` fallback) via `make_server("0.0.0.0", port, app, threaded=True)` ([main.py](../main.py#L1149-L1153)). Exposed HTTP endpoints:

| Endpoint | Method | Auth Gate | Purpose |
|---|---|---|---|
| `/` | `GET` | `is_local_client` + `authorized(query token)` | Renders mobile web UI ([templates/index.html](../templates/index.html)) |
| `/upload/<token>` | `POST` | `is_local_client` + `authorized(path token)` + `approvals.check(ip)` | Receives `multipart/form-data` uploads |
| `/shared/<token>` | `GET` | `is_local_client` + `authorized(path token)` | Lists explicitly shared PC files (`id`, `name`, `size`) |
| `/download/<token>/<file_id>` | `GET` | `is_local_client` + `authorized(path token)` + `approvals.check(ip)` | Streams a single shared file as attachment |

---

## 3. Implemented Controls Mapped to Code

| Control | Implementation | Source Location |
|---|---|---|
| **Session token generation** | 20-byte CSPRNG URL-safe token (`160` bits of entropy) generated fresh on each process launch | `TOKEN = secrets.token_urlsafe(20)` ([main.py](../main.py#L140)) |
| **Constant-time token comparison** | Prevents timing side-channels when validating URL/query tokens | `authorized()` using `secrets.compare_digest` ([main.py](../main.py#L354-L355)) |
| **Local-network IP filtering** | `@app.before_request` rejects non-private, non-loopback, non-link-local, non-CGNAT (`100.64.0.0/10`) clients with HTTP `403` (handles IPv4-mapped IPv6 `::ffff:...`) | `is_local_client()`, `restrict_to_local_network()` ([main.py](../main.py#L340-L351), [L412-L417](../main.py#L412-L417)) |
| **Interactive device approval** | First upload or download from an unseen IP blocks up to `APPROVAL_TIMEOUT` (90 s) while desktop `QMessageBox` asks the owner to **Allow** or **Block** (toggleable via UI checkbox) | `DeviceApprovals`, `on_approval_requested()` ([main.py](../main.py#L290-L332), [L1396-L1413](../main.py#L1396-L1413)) |
| **Filename sanitisation & path traversal prevention** | Normalizes Unicode (`NFC`), splits on `/` and `\`, strips illegal chars `[<>:"/\\|?*\x00-\x1f]`, leading/trailing dots/spaces, prefixes Windows reserved device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`9`, `LPT1`–`9`), caps suffix to 20 chars and UTF-8 stem to 200 bytes, falls back to `file_<hex>` | `safe_filename()` ([main.py](../main.py#L362-L374)) |
| **Executable & script blocking (uploads)** | Refuses 24 high-risk extensions case-insensitively (`.exe`, `.msi`, `.msp`, `.bat`, `.cmd`, `.com`, `.scr`, `.pif`, `.cpl`, `.ps1`, `.psm1`, `.vbs`, `.vbe`, `.js`, `.jse`, `.wsf`, `.wsh`, `.hta`, `.lnk`, `.reg`, `.jar`, `.dll`, `.appimage`, `.desktop`) | `BLOCKED_EXTENSIONS`, `is_blocked()` ([main.py](../main.py#L50-L54), [L377-L378](../main.py#L377-L378)) |
| **Atomic unique file creation & staging** | Claims destination with `"xb"` exclusive open (`_1`, `_2` suffix on collision), writes to `<name>.part`, promotes with `os.replace`, cleans up both `.part` and final placeholder on failure | `reserve_destination()`, `upload()` ([main.py](../main.py#L381-L394), [L475-L483](../main.py#L475-L483)) |
| **Request size & disk-space guards** | Enforces Flask `MAX_CONTENT_LENGTH = 8 GiB` (`413` error handler) and requires `MIN_FREE_BYTES = 50 MiB` free after `request.content_length` (`507` Insufficient Storage) | `MAX_REQUEST_BYTES`, `MIN_FREE_BYTES`, `upload()`, `too_large()` ([main.py](../main.py#L45-L46), [L458-L459](../main.py#L458-L459), [L529-L531](../main.py#L529-L531)) |
| **PC-to-phone isolation** | Only files explicitly added to `SharedFiles` are reachable; referenced by random 8-byte URL-safe `file_id`, never filesystem paths | `SharedFiles`, `list_shared()`, `download_shared()` ([main.py](../main.py#L179-L262), [L504-L527](../main.py#L504-L527)) |
| **Response security headers** | Sets `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff` on every response (plus `<meta name="referrer" content="no-referrer">`) | `add_security_headers()` ([main.py](../main.py#L420-L425)), [index.html](../templates/index.html#L8) |
| **Log & tracker token hygiene** | Suppresses Werkzeug `INFO` access logs (which print URL paths containing `TOKEN`) and records only `(ip, timestamp, outcome)` in `RequestTracker` | `setup_logging()`, `RequestTracker`, `_record_inbound_request()` ([main.py](../main.py#L98-L109), [L265-L287](../main.py#L265-L287), [L405-L409](../main.py#L405-L409)) |

---

## 4. What Is Intentionally Absent or Not Guaranteed

To avoid overstating security, note what LocalDrop **does not** currently implement:
- **No TLS / HTTPS:** Traffic is plaintext HTTP. Anyone able to passively sniff or actively MITM traffic on the same Wi-Fi segment can observe file contents and the session token.
- **No token expiration or rotation:** `TOKEN` remains valid until the desktop app closes.
- **Token in URL path/query:** `/?token=...`, `/upload/<token>`, and `/shared/<token>` place the secret in URLs (kept out of Werkzeug logs, but stored in the mobile browser's address bar/history).
- **No rate limiting or brute-force lockout:** Repeated unauthorized requests return `403` and update `Last request seen`, without backoff or IP banning.
- **No content inspection / MIME sniffing / AV scan:** `is_blocked()` checks only the single trailing suffix (`Path(filename).suffix.lower()`). Archives (`.zip`, `.7z`), Office macros (`.docm`, `.xlsm`), `.py`/`.sh` scripts, or polyglot files are permitted.
- **IP-based device identity:** `DeviceApprovals` caches approval by IPv4 address (`ip in self._approved`). On networks with rapid DHCP churn or spoofing, IP identity is weaker than a cryptographic client certificate or cookie/HMAC token.
- **Public network firewall task:** The Inno Setup installer checks **"Also allow on Public networks"** by default (`checkedonce`) so phone hotspots (which Windows often classifies as *Public*) work out of the box. While `is_local_client` still blocks external internet IPs, leaving a rule enabled on untrusted Public Wi-Fi exposes port `5000–5019` to peers on that Public Wi-Fi whenever LocalDrop is running.
- **Unsigned Windows binaries:** `LocalDrop.exe` and `LocalDrop-Setup-0.4.0.exe` have no Authenticode code-signing signature, so Windows Defender SmartScreen may warn users on first launch.

---

## 5. Residual Risks & Mitigations

| Residual Risk | Impact | Current Mitigation | Planned / Recommended Improvement |
|---|---|---|---|
| **Plaintext HTTP on shared Wi-Fi** | Eavesdropping or token theft by another host on the same LAN | Documented trusted-LAN/hotspot requirement; `DeviceApprovals` prompts on unfamiliar IPs | Optional local HTTPS mode or encrypted payload channel ([11-lessons-and-roadmap.md](11-lessons-and-roadmap.md)) |
| **Token visible in URL & browser history** | Local browser history retention on phone | `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, ephemeral per-launch token | Exchange one-time QR bootstrap token for an `HttpOnly` session cookie or `Authorization` header |
| **No upload rate limit / connection cap** | Another LAN device could flood small requests or exhaust threads | `is_local_client` + `MAX_REQUEST_BYTES` + `MIN_FREE_BYTES` | Per-IP rate limiting on bad tokens and bounded concurrent upload workers |
| **Concurrent disk exhaustion race** | Two simultaneous uploads each pass `free - MIN_FREE_BYTES` individually yet exceed total free space combined | `MIN_FREE_BYTES = 50 MiB` buffer and `.part` cleanup on `OSError` | Track cumulative in-flight `content_length` across active uploads under a lock |
| **Incomplete `BLOCKED_EXTENSIONS` / macro/script files** | `.py`, `.sh`, `.docm`, or `.zip` containing executables can still be saved | Blocks 24 common Windows/Linux runnable extensions; files are never auto-executed | Document clearly as defense-in-depth, not antivirus; optionally add user-configurable extension policy |
| **Approval keyed by IP** | IP reuse on shared DHCP could inherit prior session approval | Session-scoped (`_approved` cleared on restart); toggleable prompt | Bind session approval to a browser-held secret/cookie alongside IP |
| **Unsigned Windows executables** | SmartScreen warning; users cannot cryptographically verify publisher | Official GitHub checksums on releases (when published) | Obtain Authenticode certificate or document SHA-256 verification |

---

## 6. Prioritised Security Roadmap

1. **Immediate (Low complexity):** Move `TOKEN` out of `/upload/<token>` and `/shared/<token>` URLs into an `HttpOnly` cookie or `X-LocalDrop-Token` header after initial QR landing; track cumulative in-flight bytes against `MIN_FREE_BYTES`.
2. **Near-term (Medium complexity):** Add rate limiting on `403` token failures, optional TTL/session expiry, and one-click "Revoke approved devices" in the desktop UI.
3. **Longer-term (High complexity):** Local TLS with QR-pinned certificate fingerprint (or WebCrypto payload encryption) and code signing for Windows/Linux release binaries.

---

**Next:** [Networking Fundamentals Behind LocalDrop](02-networking-fundamentals.md)  
**Related code:** [main.py](../main.py#L140-L532) · [templates/index.html](../templates/index.html#L412-L441) · [tests/test_localdrop.py](../tests/test_localdrop.py#L199-L479)
