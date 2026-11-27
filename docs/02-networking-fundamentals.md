# Networking Fundamentals Behind LocalDrop

This guide explains the networking concepts that make LocalDrop work without internet access or cloud servers. Every topic follows four steps: plain-language explanation, technical terminology, a concrete example, and where that mechanism appears in LocalDrop's code.

---

## 1. Network Layers (TCP/IP Model)

- **Plain language:** Sending a file over Wi-Fi works like mailing a letter in nested envelopes: the app writes the message, the transport layer numbers the pieces, the internet layer addresses the destination device, and the link layer carries radio signals between devices.
- **Technical terminology:** The **TCP/IP stack** organizes communication into four layers: **Link** (IEEE 802.11 Wi-Fi / Ethernet), **Internet** (IPv4/IPv6 + ARP), **Transport** (TCP/UDP), and **Application** (HTTP).
- **Example:** When your phone uploads `photo.jpg`, HTTP formats a `POST` request, TCP splits it into ordered segments, IPv4 addresses it from `192.168.43.1` to `192.168.43.100`, and Wi-Fi transmits radio frames over 2.4 GHz or 5 GHz.
- **In LocalDrop:** LocalDrop operates at the Application layer (Flask HTTP endpoints in [main.py](../main.py#L428-L527)) over OS-managed TCP/IP sockets ([main.py](../main.py#L1149)) and inspects Link/Internet metadata via [netdiag.py](../netdiag.py).

## 2. Frames, Packets, Segments, and Application Data

- **Plain language:** Each network layer wraps the layer above it with its own small header so hardware and software at each step know what to do with the data.
- **Technical terminology:** At each layer, the Protocol Data Unit (PDU) has a specific name: **Application data** (HTTP payload) → **TCP segment** (adds source/destination ports and sequence numbers) → **IP packet** (adds source/destination IP addresses) → **Link frame** (adds MAC addresses and Wi-Fi/Ethernet framing).
- **Example:** A `5 MiB` photo is too large for one Wi-Fi frame (typically ~1,500 bytes Maximum Transmission Unit / MTU), so TCP slices it into thousands of segments, each wrapped in an IP packet and an 802.11 frame.
- **In LocalDrop:** Browser `XMLHttpRequest` passes the `FormData` file stream to the OS socket; Flask reassembles the stream into `uploaded_file` in [`upload()`](../main.py#L465-L483).

## 3. Wi-Fi (IEEE 802.11), SSIDs, Access Points, and Phone Hotspots

- **Plain language:** Devices need a shared wireless bridge to exchange radio frames. Either a router acts as that bridge, or your phone creates its own small wireless bridge (hotspot).
- **Technical terminology:** **IEEE 802.11** defines wireless LAN (WLAN) standards. An **Access Point (AP)** broadcasts a network name (**SSID**) and relays frames between wireless stations. A **phone hotspot** turns the phone into both a Wi-Fi AP and a local DHCP/DNS gateway (often also acting as a NAT router to cellular data, though LAN bridging works even when cellular data is off).
- **Example:** An Oppo A17 enables its Portable Hotspot; two Windows 10 laptops join that SSID and can `ping` each other even with mobile data disabled.
- **In LocalDrop:** The desktop UI instructs users to join the same Wi-Fi or hotspot (`02 / CONNECT YOUR DEVICE` in [main.py](../main.py#L960-L963)), and [netdiag.py](../netdiag.py#L44-L46) detects Wi-Fi keywords (`_WIFI_KEYWORDS`) and Windows Mobile Hotspot (`192.168.137.0/24`).

## 4. Wi-Fi Client Isolation (AP Isolation)

- **Plain language:** Public Wi-Fi networks (hotels, offices, cafes) often block connected devices from talking directly to each other so strangers cannot probe your laptop.
- **Technical terminology:** **AP / Client Isolation** (also called wireless isolation or station-to-station blocking) drops Layer-2/Layer-3 traffic between wireless clients associated with the same AP, allowing traffic only toward the default gateway.
- **Example:** On campus or hotel Wi-Fi, both your phone and PC get valid IP addresses and internet access, yet `http://<pc-ip>:5000` times out completely because the AP drops peer-to-peer frames.
- **In LocalDrop:** LocalDrop cannot bypass AP isolation in software; it warns users in the collapsible **"Can't open the page on your phone?"** tips box ([main.py](../main.py#L1086-L1092)) to switch to a phone hotspot.

## 5. IPv4 Addressing, Subnets, and CIDR

- **Plain language:** An IPv4 address is a 32-bit street address written as four numbers (`0`–`255`), and the subnet mask says which part identifies the neighborhood (network) and which part identifies the house (device).
- **Technical terminology:** **CIDR** (Classless Inter-Domain Routing, e.g., `192.168.1.0/24`) specifies the network prefix length (`24` bits = `255.255.255.0` mask). Two hosts on the same subnet communicate directly over Layer 2 without crossing an external router.
- **Example:** If the PC is `10.254.127.230/24` and the phone is `10.254.127.250/24`, both share the `10.254.127.0/24` subnet and exchange packets locally.
- **In LocalDrop:** [`AddressCandidate.prefix_len`](../netdiag.py#L67) stores the adapter's CIDR prefix length returned by `Get-NetIPAddress` or `ip -4 -o addr`.

## 6. Private IPv4, Shared Address Space (CGNAT), Link-Local, and Loopback

- **Plain language:** Some IP ranges are reserved for private networks, carrier-grade sharing, self-assigned fallback addresses, or talking to the same machine—never the open internet.
- **Technical terminology:**
  - **Private IPv4 (RFC 1918):** `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`.
  - **Shared Address Space / CGNAT (RFC 6598):** `100.64.0.0/10` (used by ISPs and also mesh VPNs like Tailscale).
  - **IPv4 Link-Local (RFC 3927):** `169.254.0.0/16` (APIPA auto-assigned when DHCP fails).
  - **Loopback:** `127.0.0.0/8` (always stays inside the same computer).
- **Example:** Windows Mobile Hotspot uses `192.168.137.1` (RFC 1918); Tailscale uses `100.80.12.3` (RFC 6598); an unplugged Ethernet port may hold `169.254.88.197` (RFC 3927); self-testing hits `127.0.0.1`.
- **In LocalDrop:**
  - [`_is_usable_ipv4()`](../netdiag.py#L143-L152) rejects `127.0.0.0/8`, `169.254.0.0/16`, unspecified (`0.0.0.0`), multicast, and reserved addresses as *server* advertisement candidates.
  - [`is_local_client()`](../main.py#L343-L351) accepts inbound HTTP clients from RFC 1918 (`ip.is_private`), loopback (`ip.is_loopback`), link-local (`ip.is_link_local`), and RFC 6598 (`_CGNAT = 100.64.0.0/10`), blocking public internet IPs (`8.8.8.8`, `1.1.1.1`).

## 7. ARP and DHCP

- **Plain language:** DHCP automatically hands out IP addresses when a phone or laptop joins Wi-Fi; ARP translates an IP address into the device's hardware Wi-Fi address (MAC) so the radio frame reaches the right device.
- **Technical terminology:** **DHCP (RFC 2131)** leases an IPv4 address, subnet mask, and default gateway to joining clients. **ARP (RFC 826)** broadcasts *"Who has IP X?"* on the local broadcast domain to resolve the destination MAC address.
- **Example:** When a Windows laptop connects to an Oppo A17 hotspot, the phone's DHCP server assigns the laptop an IP such as `10.254.127.230`, and ARP resolves the phone's MAC address before the first HTTP packet leaves the laptop.
- **In LocalDrop:** Because DHCP leases can change across networks or reconnects, LocalDrop provides a **Refresh address** button ([`refresh_address()`](../main.py#L1447-L1450)) that re-runs [`netdiag.probe_environment()`](../netdiag.py#L472-L482).

## 8. Ports, Sockets, `0.0.0.0` Binding, and Port Conflicts

- **Plain language:** An IP address identifies the computer; a port number identifies which program on that computer should receive the message.
- **Technical terminology:** A **socket** binds an `(IP, port, protocol)` endpoint. Binding to `0.0.0.0` (`INADDR_ANY`) listens on **all** local IPv4 interfaces simultaneously, whereas binding to `127.0.0.1` accepts only local machine traffic and binding to one specific LAN IP breaks if the user switches adapters in the dropdown. If another process already owns a port, `bind()` raises `OSError` (`EADDRINUSE`).
- **Example:** If another service is using TCP port `5000`, LocalDrop probes `5001`, `5002`, …, `5019`, then falls back to `0` (ephemeral OS-chosen port).
- **In LocalDrop:** [`port_is_free()`](../main.py#L809-L815) probes `("0.0.0.0", port)` across `PORT_CANDIDATES = range(5000, 5020)` + `[0]`, and [`start_server()`](../main.py#L1144-L1153) binds `make_server("0.0.0.0", port, app, threaded=True)`.

## 9. TCP Handshake, Segmentation, Flow Control, and Congestion Control

- **Plain language:** Before sending a file, the phone and PC knock and confirm they can hear each other, then break large files into paced chunks and re-send anything lost over Wi-Fi.
- **Technical terminology:** **TCP (RFC 9293)** establishes a connection with a 3-way handshake (`SYN` → `SYN-ACK` → `ACK`), provides reliable ordered byte streams via segmentation and sequence/ACK numbers, prevents overwhelming the receiver's buffer (**flow control** via receive window), and adapts transmission rate to packet loss or delay (**congestion control**).
- **Example:** When transferring a large video over noisy 2.4 GHz Wi-Fi, TCP automatically retransmits dropped segments and slows down rather than corrupting the uploaded file.
- **In LocalDrop:** Underlying OS TCP sockets back Werkzeug's WSGI server and Python's `urllib.request` in [`run_connection_self_test()`](../netdiag.py#L751-L782).

## 10. HTTP Semantics, Multipart Uploads, and Status Codes

- **Plain language:** HTTP is the conversation language between the phone browser and LocalDrop's Flask server—asking for the page, uploading files in labeled envelopes, and reporting clear success or error codes.
- **Technical terminology:** **HTTP (RFC 9110)** uses request methods (`GET`, `POST`), headers, and status codes. Browser file uploads use `multipart/form-data` (**RFC 7578**), encoding each selected file as a named part separated by a boundary string.
- **Example:** Selecting two photos on the phone triggers `POST /upload/<token>` with `Content-Type: multipart/form-data; boundary=----...`, and `XMLHttpRequest.upload.onprogress` tracks bytes sent to the OS socket.
- **Status codes used in LocalDrop ([main.py](../main.py#L412-L532)):**
  - `200 OK`: Page rendered, upload succeeded, shared list returned, or file downloaded.
  - `400 Bad Request`: Missing `"files"` field or all files blocked/unsaveable.
  - `403 Forbidden`: Non-local IP (`restrict_to_local_network`), invalid `TOKEN`, or owner clicked **Block** / timed out (`DeviceApprovals`).
  - `404 Not Found`: Shared file removed or deleted on PC (`download_shared`).
  - `413 Content Too Large`: Request exceeds `MAX_REQUEST_BYTES` (`8 GiB`).
  - `500 Internal Server Error`: Template render failure or unwritable receiving folder.
  - `507 Insufficient Storage`: `request.content_length > free - MIN_FREE_BYTES` (`50 MiB` safety margin).

## 11. NAT, Firewalls, and Windows Network Profiles

- **Plain language:** Firewalls act like a gatekeeper on the PC. On Windows, connecting to a new phone hotspot often marks the network as "Public," which tells Windows Firewall to silently drop incoming connections from the phone.
- **Technical terminology:** **NAT (Network Address Translation)** rewrites private source IPs to a public IP when reaching the internet—irrelevant for same-LAN devices, which stay inside the local subnet. **Windows Network Profiles** categorize each adapter as `Public`, `Private`, or `DomainAuthenticated`. Inbound rules in Windows Defender Firewall (`HNetCfg.FwPolicy2`) filter by executable path, port, protocol, and profile bitmask (`1=Domain`, `2=Private`, `4=Public`).
- **Example:** Even when `127.0.0.1:5000` works on the PC, a phone at `10.254.127.250` times out if Windows set the Wi-Fi profile to `Public` and only a `Private` firewall allow rule exists.
- **In LocalDrop:** [`netdiag.py`](../netdiag.py#L353-L646) inspects `Get-NetConnectionProfile` and `HNetCfg.FwPolicy2` rules; if `needs_public_allow` or `blocked_by_rule` is true, the GUI shows an **Allow on this network** button invoking UAC (`ShellExecuteW(..., "runas", ...)` in [`allow_firewall_windows_elevated()`](../netdiag.py#L713-L722)). On Linux, [`inspect_firewall_status()`](../netdiag.py#L681-L698) checks `ufw` and `firewalld` and shows the exact port-range command (`5000:5019/tcp`).

## 12. Why LAN Apps Work Without Internet—and HTTP vs. HTTPS Trade-Offs

- **No internet required:** Both devices sit on the same Layer-2 broadcast domain and IPv4 subnet (e.g., phone hotspot). Packets travel directly between phone and PC without ever crossing a WAN/ISP gateway or cloud server—demonstrated in [mobile-homepage.jpg](assets/screenshots/mobile-homepage.jpg) with Android's `"No internet connection"` banner.
- **Why plain HTTP is a trade-off:** HTTP avoids self-signed certificate warnings on phones, at the cost of cleartext payloads and query tokens on the Wi-Fi segment.
- **What HTTPS would add:** TLS (Transport Layer Security) would encrypt file contents and the session token against passive Wi-Fi sniffing and verify server identity—at the cost of needing either trusted local certificates or manual user certificate acceptance on every phone.

## 13. How LocalDrop's IP Discovery Works—and Where It Can Fail

LocalDrop's [`netdiag.py`](../netdiag.py) uses a two-stage strategy instead of relying on a naive single-socket guess:

1. **Instant initial guess ([`probe_default_route_ip()`](../netdiag.py#L170-L182)):** Opens an unconnected-style UDP socket (`SOCK_DGRAM`) and calls `connect(("192.0.2.1", 80))` (RFC 5737 TEST-NET-1 documentation address—no packets are actually transmitted) so the OS routing table reveals its default outbound IPv4 address immediately at startup.
2. **Background full adapter ranking ([`enumerate_ipv4_candidates()`](../netdiag.py#L442-L469) & [`rank_ipv4_candidates()`](../netdiag.py#L239-L325)):**
   - On Windows, runs a hidden PowerShell probe (`Get-NetConnectionProfile` + `Get-NetIPAddress` + `Get-NetAdapter`).
   - On Linux, runs `ip -4 -o addr show scope global`.
   - Falls back to `socket.getaddrinfo` / `gethostbyname_ex` if OS commands return nothing.
   - Filters out loopback, link-local (`169.254.x.x`), disconnected adapters, and non-preferred addresses.
   - Penalizes virtual/VPN adapters (`-120` via `_VIRTUAL_KEYWORDS`: `vethernet`, `wsl`, `hyper-v`, `virtualbox`, `vmware`, `docker`, `tailscale`, `wireguard`, `zerotier`, `openvpn`, etc.) while recognizing Windows Mobile Hotspot (`192.168.137.0/24` / `"wi-fi direct"`, `+36`) and physical Wi-Fi (`+35`) over Ethernet (`+25`).
   - Populates an **Address** dropdown whenever `len(candidates) > 1` ([main.py](../main.py#L1215)).

### Common Failure Modes
- **Multiple adapters / VPNs / WSL / Docker:** If a VPN creates a virtual interface whose name isn't in `_VIRTUAL_KEYWORDS`, or routes default traffic through a tunnel, the user can pick the physical Wi-Fi IP from the **Address** dropdown.
- **Wi-Fi client isolation:** Hotel/campus APs drop phone-to-PC frames even when the PC's IP is correct.
- **Firewall restrictions:** Windows *Public* profile or `ufw`/`firewalld` drops inbound TCP `SYN` packets silently (manifesting as `Last request seen: none yet` even though **Test connection** passes locally).
- **Mobile-data fallback:** Some phones automatically abandon a no-internet Wi-Fi hotspot and route browser requests over cellular data (`4G`/`5G`), where RFC 1918 PC addresses are unreachable.

---

**Next:** [System Architecture](04-architecture.md) · [Troubleshooting](10-troubleshooting.md)  
**Related code:** [netdiag.py](../netdiag.py) · [main.py](../main.py#L335-L355) · [main.py](../main.py#L412-L426)
