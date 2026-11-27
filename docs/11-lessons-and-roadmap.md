# Lessons Learned and Future Roadmap

This document captures the architectural and engineering lessons identified during LocalDrop's development alongside a prioritised roadmap separating immediate engineering fixes from longer-term proposals.

---

## 1. Key Engineering Lessons (Author-Confirmed)

1. **Design architecture and versioning early:** As LocalDrop grew from a 113-line prototype (`app.py`) to a 1,484-line application (`main.py`) plus diagnostics (`netdiag.py`), informal versioning (`v0.0`–`v0.2` → `1.2.1` → `0.4.0`) and a single large GUI/server module made maintenance heavier than necessary.
2. **Separate responsibilities into focused modules:** Splitting networking/adapter discovery, HTTP route/upload handling, PyQt5 presentation, and packaging configuration earlier improves readability, unit testability, and cross-platform support.
3. **Prioritise automated integration tests early:** Relying primarily on manual hotspot testing slows iteration and hides edge-case regressions (such as frontend JSON parsing mismatches, disk-space edge cases, and layout sizing).
4. **Verify end-to-end across real boundaries:** Checking that a file actually arrived on disk—rather than assuming a `200 OK` or clean Python trace means success—catches boundary bugs between backend JSON contracts and browser JavaScript.

---

## 2. Prioritised Engineering Roadmap

Items below are **proposed future improvements** and are **not** currently implemented in `v0.4.0`:

### Immediate Priorities (High Impact / Low-to-Medium Complexity)
1. **Modularize [main.py](../main.py):** Split Flask routes/security helpers (`server.py`), file storage/registry (`storage.py`), and PyQt5 widgets (`ui.py`) out of the single 1,484-line `main.py` file.
2. **Standardize Semantic Versioning & Add `LICENSE`:** Align `APP_VERSION`, `CHANGELOG.md`, and Git tags under one consistent SemVer sequence, and commit the GPLv3 `LICENSE` file referenced by [README.md](../README.md).
3. **Verify Installer, Linux Builds, and GitHub Releases:** Run an end-to-end manual verification pass on `LocalDrop-Setup-<ver>.exe`, test `.tar.gz`/`.AppImage` on a physical Linux system, add SHA-256 checksum generation to [build.py](../build.py), and wire release publication in [build.yml](../.github/workflows/build.yml).
4. **Move Session Token Out of Action URLs:** Exchange the QR bootstrap token at `GET /` for an `HttpOnly` session cookie or `X-LocalDrop-Token` header on `/upload`, `/shared`, and `/download`, reducing URL exposure.
5. **Track In-Flight Concurrent Upload Space:** Account for concurrent active `content_length` totals under a lock when checking `MIN_FREE_BYTES`.

### Near-Term Security & Reliability Proposals
6. **Token Expiry & Device Revocation:** Add configurable token TTL/regeneration without restarting the app, plus a UI button to clear or revoke approved devices in `DeviceApprovals`.
7. **Rate Limiting:** Throttle repeated `403` token failures per IP to mitigate brute-force attempts on shared networks.
8. **Automated Integration & Browser Tests:** Add headless browser (Playwright) tests for `templates/index.html` drag-and-drop, progress updates, and `Receive from PC` polling, plus multi-client concurrency tests.

### Longer-Term Proposals
9. **Local HTTPS / Encrypted Transport:** Explore self-signed TLS with QR-embedded certificate fingerprint pinning (or WebCrypto payload encryption) so transfers remain confidential even on untrusted Wi-Fi.
10. **Resumable Chunked Uploads:** Support chunked uploads and resume checkpoints for multi-gigabyte videos over unstable wireless links.
11. **mDNS Discovery (RFC 6762):** Advertise `localdrop.local` via Multicast DNS so returning devices can reconnect more easily.
12. **Code Signing & Internationalisation:** Obtain Windows Authenticode / Linux package signatures to eliminate SmartScreen warnings, and extract UI strings for localisation.

---

**Next:** [Open Items & Verification Gaps](open-items.md) · [Documentation Hub](README.md)  
**Related code:** [main.py](../main.py) · [build.py](../build.py) · [tests/test_localdrop.py](../tests/test_localdrop.py)
