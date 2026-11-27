# Practical Troubleshooting

This guide helps diagnose and resolve connectivity, firewall, upload, and packaging issues in LocalDrop. All ports (`5000`–`5019`, fallback `0`), routes (`/`, `/upload/<token>`, `/shared/<token>`, `/download/<token>/<file_id>`), and log paths match the current codebase.

---

## 1. Connectivity & Network Issues

| Symptom | Likely Cause | Diagnostic | Solution |
|---|---|---|---|
| **Phone browser times out / cannot open QR URL** | Windows classified the Wi-Fi or hotspot as a **Public** network without an allow rule | Check `Last request seen` in panel 02 (`none yet` means packets never reached LocalDrop); check firewall banner | Click **Allow on this network** in LocalDrop's red banner (grants UAC), or switch the Wi-Fi profile to **Private** in Windows Settings → Network & internet |
| **Wrong IP shown in QR code (`172.x`, `192.168.56.x`, `100.x`)** | VPN (Tailscale, WireGuard, OpenVPN), WSL/Hyper-V, Docker, or VirtualBox adapter selected | Open **Address** dropdown in panel 02 or run `ipconfig` / `ip addr` | Pick your physical Wi-Fi or Mobile Hotspot (`192.168.137.1`) address in **Address**, or click **Refresh address** after disconnecting VPN |
| **PC self-test passes on `127.0.0.1` but fails on LAN IP** | Third-party security suite, strict adapter binding, or stale interface state | Click **Test connection** in panel 02 | Click **Refresh address**, temporarily pause VPN/antivirus firewall, or test another adapter in **Address** |
| **Phone loads nothing on office/hotel/campus Wi-Fi** | AP / Client Isolation blocks peer-to-peer traffic between Wi-Fi clients | Both devices have internet, `Last request seen` stays `none yet`, and `Test-NetConnection` from another PC fails | Switch both devices to a **phone mobile hotspot** or a private home router |
| **Android/iOS refuses to load local HTTP when hotspot has no internet** | Phone switched to cellular data (`4G`/`5G`), or browser upgraded `http://` to `https://` | Check mobile status bar / URL bar (`https://` instead of `http://`) | Disable *"Switch to mobile data automatically"* (or briefly turn off cellular data) and ensure the URL starts with `http://` |
| **Linux phone connections time out** | `ufw` or `firewalld` is blocking TCP `5000`–`5019` | Check banner in panel 02 or run `sudo ufw status` | Run `sudo ufw allow 5000:5019/tcp` or `sudo firewall-cmd --add-port=5000-5019/tcp` |

---

## 2. Diagnostic Commands

### Windows (PowerShell)

```powershell
# 1. Inspect IPv4 addresses across physical and virtual adapters
ipconfig

# 2. Check whether your Wi-Fi/hotspot profile is Public or Private
Get-NetConnectionProfile

# 3. Check whether Windows Defender Firewall is enabled per profile
Get-NetFirewallProfile

# 4. Confirm which process is listening on LocalDrop's port (default 5000..5019)
netstat -ano | findstr :5000

# 5. Test TCP reachability from another Windows PC on the same LAN
Test-NetConnection <PC_LAN_IP> -Port 5000
```

### Linux

```bash
# 1. Inspect active IPv4 interfaces
ip addr

# 2. Check default route and gateway
ip route

# 3. Verify LocalDrop's listening TCP socket (ports 5000-5019)
ss -tulpn | grep -E '50(0[0-9]|1[0-9])'

# 4. Check ufw firewall status (or firewall-cmd --list-ports)
sudo ufw status
```

---

## 3. Application, Upload & Packaging Issues

| Symptom | Likely Cause | Diagnostic | Solution |
|---|---|---|---|
| **`403` "Access denied" / "Unauthorized"** | Old QR code from a previous launch, or non-local client IP (`is_local_client` rejected) | Check `Last request seen` (`denied (bad token)` or `blocked (non-local IP)`) | Re-scan the current QR code; ensure phone is not routing through a cloud proxy/VPN |
| **`403` "PC owner did not approve this device"** | Clicked **Block** or missed the 90-second approval prompt | Check desktop window for approval prompt | Retry upload/download (if blocked, restart LocalDrop or uncheck *"Ask me before allowing a new device"*) |
| **Upload rejected (`400` "Blocked for safety")** | File extension is in `BLOCKED_EXTENSIONS` (`.exe`, `.bat`, `.ps1`, `.js`, etc.) | Check response message on phone | Compress into a `.zip` archive or edit `BLOCKED_EXTENSIONS` in [main.py](../main.py#L50-L54) if running from source |
| **`413` "Upload is larger than the request size limit"** | Single HTTP `POST /upload` exceeded `MAX_REQUEST_BYTES` (`8 GiB`) | Check total size of selected batch | Split files into smaller batches under `8 GiB` per request |
| **`507` "Not enough free disk space on the PC"** | Target volume has less than `content_length + 50 MiB` (`MIN_FREE_BYTES`) free | Check free space on receiving drive | Free disk space or choose another drive via **Browse folder** |
| **Folder not writable warning** | Selected receiving directory lacks OS write permission | Shown immediately by `choose_folder()` probe | Pick a user-writable directory such as `Desktop\LocalDrop` or `Downloads` |
| **Desktop shows `● SERVER ERROR` on launch** | All ports `5000..5019` + fallback failed, or `templates/index.html` missing | Check `%APPDATA%\LocalDrop\localdrop.log` (Windows) or `~/.config/LocalDrop/localdrop.log` (Linux) | Verify `templates/index.html` is bundled in `_internal/templates/` and check for conflicting security software |
| **Windows Defender SmartScreen "protected your PC"** | `LocalDrop.exe` and `LocalDrop-Setup-0.4.0.exe` are unsigned | Publisher shows as Unknown | Verify source repository, click **More info** → **Run anyway** |
| **Installer fails to add firewall rule or install to Program Files** | UAC elevation declined (`PrivilegesRequired=admin` in `localdrop.iss`) | Setup aborts or phone still blocked | Re-run installer as Administrator or use the portable `.zip` and **Allow on this network** button |
| **Running from source fails (`ModuleNotFoundError` / Qt platform error)** | Dependencies not installed or Linux Qt/XCB system libraries missing | Run `python main.py` in terminal to see traceback | Run `pip install -r requirements.txt`; on Debian/Ubuntu install `libxcb-xinerama0` / distribution Qt5 runtime packages |

---

**Next:** [Lessons Learned & Roadmap](11-lessons-and-roadmap.md) · [Glossary](glossary.md)  
**Related code:** [netdiag.py](../netdiag.py) · [main.py](../main.py#L44-L133) · [build/localdrop.iss](../build/localdrop.iss)
