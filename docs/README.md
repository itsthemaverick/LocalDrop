# LocalDrop Documentation

Welcome to the engineering documentation for **LocalDrop** (`v0.4.0`)—an open-source desktop and mobile-browser application for two-way local-network file transfers without internet access or cloud servers, built by [`github.com/itsthemaverick`](https://github.com/itsthemaverick).

---

## Visual Product Overview

| Desktop App (`LocalDropWindow`) | Mobile Web UI (`Send to PC` & `Receive from PC`) |
|---|---|
| ![LocalDrop desktop main window](assets/screenshots/desktop-main-window.png) | ![LocalDrop mobile homepage on Android without internet](assets/screenshots/mobile-homepage.jpg) |

---

## Choose Your Reading Path

### 1. 2-Minute Recruiter & Reviewer Summary
Evaluate the product, technology stack, verifiable engineering skills, resume summaries, and technical interview Q&As.
- Start here: **[Recruiter & Portfolio Summary](00-recruiter-summary.md)**

### 2. 15-Minute Engineering Tour
Review the architecture, trade-offs, security boundaries, packaging pipeline, and test evidence.
1. **[Engineering Design Decisions](03-design-decisions.md)** — Why Wi-Fi/HTTP, PyQt5 + Flask, QR pairing, and Inno Setup were chosen.
2. **[System Architecture](04-architecture.md)** — Mermaid context/component/sequence diagrams, threading model, and atomic file writes.
3. **[Security & Threat Model](05-security.md)** — Controls mapped to code, threat boundaries, and honest residual risks.
4. **[Build & Packaging](07-build-and-packaging.md)** — PyInstaller, `sys._MEIPASS`, Inno Setup firewall rules, and Linux staging.
5. **[Testing & Quality](09-testing.md)** — 20 automated tests, reproducible loopback benchmark, and verified vs. unverified matrix.

### 3. Learn the Networking Behind LocalDrop
Understand how devices find and transfer files over a hotspot or Wi-Fi LAN without internet connectivity.
1. **[Networking Fundamentals Behind LocalDrop](02-networking-fundamentals.md)** — TCP/IP layers, IEEE 802.11, RFC 1918/6598/3927, ARP/DHCP, `0.0.0.0` sockets, Windows profiles, and `netdiag.py` failure modes.
2. **[Practical Troubleshooting](10-troubleshooting.md)** — Symptom → Cause → Diagnostic → Solution tables and PowerShell/Linux commands.
3. **[Glossary](glossary.md)** — Quick definitions of networking, Qt, HTTP, security, and packaging terms.

---

## Full Documentation Index

| Document | Focus |
|---|---|
| [00-recruiter-summary.md](00-recruiter-summary.md) | Two-minute product/engineering brief, skills table, resume bullets, interview Q&As |
| [01-journey.md](01-journey.md) | First-person story from hotspot `ping` experiments to `v0.4.0` |
| [02-networking-fundamentals.md](02-networking-fundamentals.md) | Networking tutorial grounded in LocalDrop's code and standards |
| [03-design-decisions.md](03-design-decisions.md) | Architecture Decision Records (ADRs) and trade-offs |
| [04-architecture.md](04-architecture.md) | System diagrams, thread communication, paths, and error handling |
| [05-security.md](05-security.md) | Threat model, implemented controls, and security roadmap |
| [06-ui-and-design-system.md](06-ui-and-design-system.md) | Desktop and mobile UI design specs and complete screenshot gallery |
| [07-build-and-packaging.md](07-build-and-packaging.md) | PyInstaller, Inno Setup, Linux packaging, and artifact verification |
| [08-ci-cd-and-releases.md](08-ci-cd-and-releases.md) | GitHub Actions workflow, versioning history, and release checklist |
| [09-testing.md](09-testing.md) | Unit/integration tests, `scripts/benchmark.py` results, manual matrix |
| [10-troubleshooting.md](10-troubleshooting.md) | Diagnostics for firewall, VPN, client isolation, and upload errors |
| [11-lessons-and-roadmap.md](11-lessons-and-roadmap.md) | Engineering lessons learned and prioritised roadmap |
| [glossary.md](glossary.md) | Technical glossary |
| [open-items.md](open-items.md) | Unverified artifacts, missing screenshots, and open engineering items |

---

**Next:** [Recruiter Summary](00-recruiter-summary.md) · [Back to Repository README](../README.md)
