# Changelog

## 0.4.0 (v0.4)
- **Send documents & files from PC to phone:** Added a **Send to Phone** queue in the desktop app (via file picker or drag-and-drop) and a **Receive from PC** tab on the phone web UI with live sync and one-tap downloads, protected by the same session token, local-network filter, and device approval check.

## 1.2.1 (v0.3)
- **Windows Firewall (Public & Private networks):** Added an installer task ("Also allow on Public networks (needed for most phone hotspots)", checked by default) and idempotent rule replacement on reinstall/upgrade.
- **In-app firewall guidance:** Detects when Windows is on a Public network without an allow rule (or when a Block rule exists) and shows an **Allow on this network** button (via UAC) plus a shortcut to Network settings; shows `ufw` / `firewalld` commands on Linux when active.
- **Smarter IP address selection:** Enumerates all usable IPv4 addresses, filters out loopback, link-local (`169.254.x.x`), and virtual/VPN adapters where identifiable, supports Windows Mobile Hotspot (`192.168.137.1`), and lets you pick another address from a dropdown when multiple adapters exist.
- **Built-in self-diagnostics:** Displays **Last request seen** (recording all inbound requests, including rejected ones, without ever logging the token), adds a **Test connection** button (verifying both loopback and the chosen LAN IP), adds a collapsible **Can't open the page?** phone-troubleshooting guide, and surfaces startup/template errors in the UI and `localdrop.log`.

## 1.2.0
- Initial public desktop + mobile upload release with QR pairing, per-device approval, executable extension blocking, and Windows/Linux installers.
