"""Pure-Python network, address-selection, and firewall diagnostics for LocalDrop."""
from __future__ import annotations

import base64
import ctypes
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

_VIRTUAL_KEYWORDS = (
    "vethernet",
    "wsl",
    "hyper-v",
    "virtualbox",
    "vbox",
    "vmware",
    "vmnet",
    "docker",
    "podman",
    "tailscale",
    "wireguard",
    "zerotier",
    "tap-windows",
    "openvpn",
    "nordlynx",
    "protonvpn",
    "hamachi",
    "radmin",
    "loopback",
    "npcap",
    "km-test",
    "teredo",
    "isatap",
)

_WIFI_KEYWORDS = ("wi-fi", "wifi", "wlan", "wireless", "802.11")
_ETHERNET_KEYWORDS = ("ethernet", "lan", "eth", "enp", "eno", "ens")
_HOTSPOT_NET = ipaddress.ip_network("192.168.137.0/24")
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_PROFILE_CATEGORY_MAP = {
    "0": "Public",
    "1": "Private",
    "2": "DomainAuthenticated",
    "public": "Public",
    "private": "Private",
    "domainauthenticated": "DomainAuthenticated",
    "domain": "DomainAuthenticated",
}


@dataclass
class AddressCandidate:
    ip: str
    interface: str = ""
    description: str = ""
    prefix_len: int = 24
    is_virtual: bool = False
    is_hotspot: bool = False
    is_wifi: bool = False
    is_ethernet: bool = False
    profile_category: str = ""
    score: int = 0

    @property
    def label(self) -> str:
        tags: list[str] = []
        if self.is_hotspot:
            tags.append("Mobile Hotspot")
        elif self.interface:
            tags.append(self.interface)
        elif self.description:
            tags.append(self.description)
        if self.profile_category:
            tags.append(self.profile_category)
        if self.is_virtual and not self.is_hotspot:
            tags.append("virtual")
        return f"{self.ip}  ({', '.join(tags)})" if tags else self.ip


@dataclass
class NetworkProfileInfo:
    name: str
    interface: str
    interface_index: int | None
    category: str
    ipv4_connectivity: str = ""


@dataclass
class FirewallStatus:
    supported: bool = True
    profiles: list[NetworkProfileInfo] = field(default_factory=list)
    active_categories: set[str] = field(default_factory=set)
    has_public_profile: bool = False
    firewall_enabled_public: bool = True
    firewall_enabled_private: bool = True
    allowed_on_private: bool = False
    allowed_on_public: bool = False
    blocked_by_rule: bool = False
    needs_public_allow: bool = False
    needs_attention: bool = False
    linux_firewall: str = ""
    summary: str = ""
    action_command: str = ""


@dataclass
class SelfTestResult:
    loopback_ok: bool
    lan_ok: bool
    loopback_detail: str
    lan_detail: str
    summary: str
    next_step: str


def _as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _normalize_category(value) -> str:
    if value is None:
        return ""
    key = str(value).strip().lower()
    return _PROFILE_CATEGORY_MAP.get(key, str(value).strip())


def _is_usable_ipv4(ip_str: str) -> ipaddress.IPv4Address | None:
    try:
        ip = ipaddress.ip_address((ip_str or "").strip())
    except ValueError:
        return None
    if not isinstance(ip, ipaddress.IPv4Address):
        return None
    if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        return None
    return ip


def _is_virtual_adapter(interface: str, description: str, virtual_flag: bool, ip_obj: ipaddress.IPv4Address) -> tuple[bool, bool]:
    """Return (is_virtual, is_hotspot)."""
    combined = f"{interface} {description}".lower()
    is_hotspot = ip_obj in _HOTSPOT_NET or "wi-fi direct" in combined
    if is_hotspot:
        return False, True
    if virtual_flag:
        return True, False
    if any(kw in combined for kw in _VIRTUAL_KEYWORDS):
        return True, False
    if re.search(r"\b(tun|tap|wg)\d*\b", combined):
        return True, False
    return False, False


def probe_default_route_ip() -> str | None:
    """Learn the IPv4 address Windows/Linux picks for the default route (no packets sent)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        ip = sock.getsockname()[0]
        if _is_usable_ipv4(ip):
            return ip
    except OSError:
        return None
    finally:
        sock.close()
    return None


def _run_hidden(cmd: list[str], timeout: float = 4.0) -> str:
    kwargs: dict = {
        "capture_output": True,
        "text": True,
        "timeout": timeout,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = _CREATE_NO_WINDOW
    proc = subprocess.run(cmd, **kwargs)
    if proc.returncode != 0 and not proc.stdout.strip():
        return ""
    return proc.stdout


def parse_net_connection_profile_json(raw_json: str) -> list[NetworkProfileInfo]:
    """Parse JSON from PowerShell Get-NetConnectionProfile into normalized profile objects."""
    if not raw_json or not raw_json.strip():
        return []
    try:
        data = json.loads(raw_json)
    except ValueError:
        return []

    if isinstance(data, dict) and "profiles" in data:
        items = _as_list(data.get("profiles"))
    else:
        items = _as_list(data)

    profiles: list[NetworkProfileInfo] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        category = _normalize_category(item.get("Category", item.get("NetworkCategory")))
        if not category:
            continue
        idx = item.get("InterfaceIndex")
        try:
            idx_int = int(idx) if idx is not None else None
        except (TypeError, ValueError):
            idx_int = None
        profiles.append(
            NetworkProfileInfo(
                name=str(item.get("Name") or ""),
                interface=str(item.get("InterfaceAlias") or ""),
                interface_index=idx_int,
                category=category,
                ipv4_connectivity=str(item.get("IPv4Connectivity") or ""),
            )
        )
    return profiles


def rank_ipv4_candidates(
    raw_records: list[dict],
    profiles: list[NetworkProfileInfo] | None = None,
    default_route_ip: str | None = None,
) -> list[AddressCandidate]:
    """Filter, score, deduplicate, and sort IPv4 candidates (best first)."""
    profile_by_index: dict[int, NetworkProfileInfo] = {}
    profile_by_alias: dict[str, NetworkProfileInfo] = {}
    for prof in profiles or []:
        if prof.interface_index is not None:
            profile_by_index[prof.interface_index] = prof
        if prof.interface:
            profile_by_alias[prof.interface.lower()] = prof

    best_by_ip: dict[str, AddressCandidate] = {}
    for rec in raw_records:
        ip_str = str(rec.get("IPAddress") or rec.get("ip") or "").strip()
        ip_obj = _is_usable_ipv4(ip_str)
        if ip_obj is None:
            continue

        status = str(rec.get("Status") or "").strip().lower()
        addr_state = str(rec.get("AddressState") or "").strip().lower()
        if status and status not in ("up", "unknown"):
            continue
        if addr_state and addr_state not in ("preferred",):
            continue

        iface = str(rec.get("InterfaceAlias") or rec.get("interface") or "").strip()
        desc = str(rec.get("Desc") or rec.get("description") or "").strip()
        virtual_flag = bool(rec.get("Virtual", False))
        try:
            prefix_len = int(rec.get("PrefixLength", 24))
        except (TypeError, ValueError):
            prefix_len = 24

        is_virtual, is_hotspot = _is_virtual_adapter(iface, desc, virtual_flag, ip_obj)
        combined = f"{iface} {desc}".lower()
        is_wifi = is_hotspot or any(kw in combined for kw in _WIFI_KEYWORDS)
        is_ethernet = (not is_wifi) and any(kw in combined for kw in _ETHERNET_KEYWORDS)

        prof = None
        idx = rec.get("InterfaceIndex")
        if idx is not None:
            try:
                prof = profile_by_index.get(int(idx))
            except (TypeError, ValueError):
                prof = None
        if prof is None and iface:
            prof = profile_by_alias.get(iface.lower())

        score = 0
        score += -120 if is_virtual else 100
        if status == "up":
            score += 30
        if prof is not None:
            score += 40
            if prof.ipv4_connectivity.lower() in ("localnetwork", "internet", "subnet"):
                score += 10
        if is_hotspot:
            score += 36
        elif is_wifi:
            score += 35
        elif is_ethernet:
            score += 25
        if default_route_ip and ip_str == default_route_ip:
            score += 20
        if ip_obj.is_private and ip_obj not in _CGNAT_NET:
            score += 10

        candidate = AddressCandidate(
            ip=ip_str,
            interface=iface,
            description=desc,
            prefix_len=prefix_len,
            is_virtual=is_virtual,
            is_hotspot=is_hotspot,
            is_wifi=is_wifi,
            is_ethernet=is_ethernet,
            profile_category=prof.category if prof else "",
            score=score,
        )
        prev = best_by_ip.get(ip_str)
        if prev is None or candidate.score > prev.score:
            best_by_ip[ip_str] = candidate

    return sorted(best_by_ip.values(), key=lambda c: (not c.is_virtual, c.score, c.ip), reverse=True)


def _socket_fallback_records() -> list[dict]:
    records: list[dict] = []
    seen: set[str] = set()
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        for info in infos:
            ip = info[4][0]
            if ip not in seen:
                seen.add(ip)
                records.append({"IPAddress": ip})
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip not in seen:
                seen.add(ip)
                records.append({"IPAddress": ip})
    except OSError:
        pass
    default_ip = probe_default_route_ip()
    if default_ip and default_ip not in seen:
        records.append({"IPAddress": default_ip})
    return records


_WINDOWS_PROBE_SCRIPT = r"""
$profiles = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | ForEach-Object {
    @{
        Name = $_.Name
        InterfaceAlias = $_.InterfaceAlias
        InterfaceIndex = $_.InterfaceIndex
        Category = $_.NetworkCategory.ToString()
        IPv4Connectivity = $_.IPv4Connectivity.ToString()
    }
})
$addresses = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | ForEach-Object {
    $a = Get-NetAdapter -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue
    @{
        InterfaceIndex = $_.InterfaceIndex
        InterfaceAlias = $_.InterfaceAlias
        IPAddress = $_.IPAddress
        PrefixLength = $_.PrefixLength
        AddressState = $_.AddressState.ToString()
        Desc = if ($a) { $a.InterfaceDescription } else { "" }
        Status = if ($a) { $a.Status.ToString() } else { "" }
        Virtual = if ($a) { [bool]$a.Virtual } else { $false }
    }
})
$fw = New-Object -ComObject HNetCfg.FwPolicy2
$rules = @($fw.Rules | Where-Object {
    $_.Enabled -and $_.Direction -eq 1 -and (
        $_.ApplicationName -like "*LocalDrop*" -or
        $_.ApplicationName -like "*python*" -or
        $_.Name -like "*LocalDrop*" -or
        [string]::IsNullOrEmpty($_.ApplicationName)
    )
} | ForEach-Object {
    @{
        Name = $_.Name
        App = $_.ApplicationName
        Action = $_.Action
        Profiles = $_.Profiles
        LocalPorts = $_.LocalPorts
        Protocol = $_.Protocol
    }
})
@{
    profiles = $profiles
    addresses = $addresses
    current_profiles = $fw.CurrentProfileTypes
    firewall_enabled = @{
        Domain = [bool]$fw.FirewallEnabled(1)
        Private = [bool]$fw.FirewallEnabled(2)
        Public = [bool]$fw.FirewallEnabled(4)
    }
    rules = $rules
} | ConvertTo-Json -Compress -Depth 4
"""


def _query_windows_probe() -> dict | None:
    if not sys.platform.startswith("win"):
        return None
    try:
        encoded = base64.b64encode(_WINDOWS_PROBE_SCRIPT.encode("utf-16le")).decode("ascii")
        out = _run_hidden(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            timeout=6.0,
        )
        if not out.strip():
            return None
        parsed = json.loads(out)
        return parsed if isinstance(parsed, dict) else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _parse_linux_ip_addr(raw_output: str) -> list[dict]:
    records: list[dict] = []
    for line in raw_output.splitlines():
        match = re.match(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", line.strip())
        if not match:
            continue
        iface, ip, prefix = match.group(1), match.group(2), int(match.group(3))
        records.append({
            "InterfaceAlias": iface,
            "IPAddress": ip,
            "PrefixLength": prefix,
            "Status": "Up",
            "AddressState": "Preferred",
        })
    return records


def enumerate_ipv4_candidates(probe: dict | None = None) -> list[AddressCandidate]:
    """Enumerate usable IPv4 addresses sorted from best LAN/hotspot choice to fallback."""
    default_ip = probe_default_route_ip()
    raw_records: list[dict] = []
    profiles: list[NetworkProfileInfo] = []

    if sys.platform.startswith("win"):
        win_probe = probe if probe is not None else _query_windows_probe()
        if win_probe:
            profiles = parse_net_connection_profile_json(json.dumps({"profiles": win_probe.get("profiles")}))
            raw_records = [r for r in _as_list(win_probe.get("addresses")) if isinstance(r, dict)]
    elif sys.platform.startswith("linux"):
        try:
            out = _run_hidden(["ip", "-4", "-o", "addr", "show", "scope", "global"], timeout=2.5)
            raw_records = _parse_linux_ip_addr(out)
        except (OSError, subprocess.SubprocessError):
            raw_records = []

    if not raw_records:
        raw_records = _socket_fallback_records()

    candidates = rank_ipv4_candidates(raw_records, profiles=profiles, default_route_ip=default_ip)
    if not candidates:
        fallback = _socket_fallback_records()
        candidates = rank_ipv4_candidates(fallback, profiles=profiles, default_route_ip=default_ip)
    if not candidates:
        candidates = [AddressCandidate(ip="127.0.0.1", interface="Loopback", score=0)]
    return candidates


def probe_environment(exe_path: str | None = None, port: int = 5000) -> tuple[list[AddressCandidate], FirewallStatus]:
    """Collect IPv4 candidates and firewall status in a single OS query where possible."""
    if sys.platform.startswith("win"):
        probe = _query_windows_probe()
        candidates = enumerate_ipv4_candidates(probe=probe)
        if probe:
            fw_status = parse_windows_network_state(json.dumps(probe), exe_path or sys.executable, port=port)
        else:
            fw_status = FirewallStatus(supported=True, summary="")
        return candidates, fw_status
    return enumerate_ipv4_candidates(), inspect_firewall_status(exe_path=exe_path, port=port)


def select_best_ip() -> str:
    """Return the highest-ranked IPv4 address for LAN/hotspot connections."""
    return enumerate_ipv4_candidates()[0].ip


def _normalize_win_path(path_str: str) -> str:
    if not path_str:
        return ""
    expanded = os.path.expandvars(path_str.strip().strip('"'))
    return os.path.normcase(os.path.normpath(expanded))


def _port_matches(local_ports: str | None, port: int) -> bool:
    if not local_ports or str(local_ports).strip() in ("*", "Any", "any"):
        return True
    for part in str(local_ports).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            try:
                if int(lo_s) <= port <= int(hi_s):
                    return True
            except ValueError:
                continue
        else:
            try:
                if int(part) == port:
                    return True
            except ValueError:
                continue
    return False


def _rule_profiles_mask(profiles_val) -> int:
    """Convert HNetCfg.FwPolicy2 Profiles value (int bitmask or string) to bitmask (1=Dom, 2=Priv, 4=Pub)."""
    if profiles_val is None:
        return 0
    if isinstance(profiles_val, int):
        return profiles_val
    text = str(profiles_val).strip().lower()
    try:
        return int(text)
    except ValueError:
        pass
    if "any" in text or "all" in text:
        return 7
    mask = 0
    if "domain" in text:
        mask |= 1
    if "private" in text:
        mask |= 2
    if "public" in text:
        mask |= 4
    return mask


def parse_windows_network_state(raw_json: str, exe_path: str, port: int = 5000) -> FirewallStatus:
    """Parse mocked or live PowerShell JSON containing profiles + HNetCfg.FwPolicy2 firewall state."""
    if not raw_json or not raw_json.strip():
        return FirewallStatus(supported=True, summary="Could not inspect Windows Firewall state.")
    try:
        data = json.loads(raw_json)
    except ValueError:
        return FirewallStatus(supported=True, summary="Could not parse Windows Firewall state.")

    if not isinstance(data, dict):
        return FirewallStatus(supported=True, summary="Could not parse Windows Firewall state.")

    profiles = parse_net_connection_profile_json(json.dumps({"profiles": data.get("profiles")}))
    active_categories = {p.category for p in profiles if p.category}
    current_mask = int(data.get("current_profiles") or 0)
    if current_mask & 4:
        active_categories.add("Public")
    if current_mask & 2:
        active_categories.add("Private")
    if current_mask & 1:
        active_categories.add("DomainAuthenticated")

    fw_enabled = data.get("firewall_enabled") or {}
    enabled_private = bool(fw_enabled.get("Private", True))
    enabled_public = bool(fw_enabled.get("Public", True))

    norm_exe = _normalize_win_path(exe_path)
    allow_mask = 0
    block_mask = 0

    for rule in _as_list(data.get("rules")):
        if not isinstance(rule, dict):
            continue
        proto = rule.get("Protocol", 256)
        try:
            proto_int = int(proto)
        except (TypeError, ValueError):
            proto_str = str(proto).strip().lower()
            proto_int = 6 if proto_str == "tcp" else (256 if proto_str in ("any", "") else 0)
        if proto_int not in (6, 256):
            continue

        app_path = _normalize_win_path(str(rule.get("App") or rule.get("Program") or ""))
        if app_path:
            if app_path != norm_exe:
                continue
        else:
            # Port-wide rule without an explicit ApplicationName must explicitly match our port.
            if not _port_matches(rule.get("LocalPorts"), port) or str(rule.get("LocalPorts") or "*") in ("*", "Any"):
                continue

        if not _port_matches(rule.get("LocalPorts"), port):
            continue

        mask = _rule_profiles_mask(rule.get("Profiles"))
        action = rule.get("Action")
        is_allow = action == 1 or str(action).strip().lower() == "allow"
        is_block = action == 0 or str(action).strip().lower() == "block"
        if is_allow:
            allow_mask |= mask
        elif is_block:
            block_mask |= mask

    active_mask = 0
    if "DomainAuthenticated" in active_categories:
        active_mask |= 1
    if "Private" in active_categories:
        active_mask |= 2
    if "Public" in active_categories:
        active_mask |= 4

    has_public = "Public" in active_categories
    has_private = "Private" in active_categories
    allowed_on_private = bool(allow_mask & 2)
    allowed_on_public = bool(allow_mask & 4)
    blocked_by_rule = bool(block_mask & (active_mask or 6))

    needs_public_allow = has_public and enabled_public and not allowed_on_public and not blocked_by_rule
    needs_private_allow = has_private and enabled_private and not allowed_on_private and not blocked_by_rule
    needs_attention = blocked_by_rule or needs_public_allow or needs_private_allow

    if blocked_by_rule:
        summary = "Windows Firewall has a Block rule for this app. Click 'Allow on this network' to replace it."
    elif needs_public_allow:
        summary = "Your active Wi-Fi/hotspot is marked Public. Windows Firewall may block your phone until allowed."
    elif needs_private_allow:
        summary = "No Windows Firewall allow rule was found for this app on Private networks."
    else:
        summary = ""

    return FirewallStatus(
        supported=True,
        profiles=profiles,
        active_categories=active_categories,
        has_public_profile=has_public,
        firewall_enabled_public=enabled_public,
        firewall_enabled_private=enabled_private,
        allowed_on_private=allowed_on_private,
        allowed_on_public=allowed_on_public,
        blocked_by_rule=blocked_by_rule,
        needs_public_allow=needs_public_allow,
        needs_attention=needs_attention,
        summary=summary,
    )


def parse_linux_firewall_state(ufw_active: bool, firewalld_active: bool) -> FirewallStatus:
    """Build Linux firewall guidance when ufw or firewalld is active."""
    if ufw_active:
        cmd = "sudo ufw allow 5000:5019/tcp"
        return FirewallStatus(
            supported=True,
            needs_attention=True,
            linux_firewall="ufw",
            action_command=cmd,
            summary=f"ufw firewall is active. Allow ports with:  {cmd}",
        )
    if firewalld_active:
        cmd = "sudo firewall-cmd --add-port=5000-5019/tcp"
        return FirewallStatus(
            supported=True,
            needs_attention=True,
            linux_firewall="firewalld",
            action_command=cmd,
            summary=f"firewalld is active. Allow ports with:  {cmd}",
        )
    return FirewallStatus(supported=True, needs_attention=False)


def inspect_firewall_status(exe_path: str | None = None, port: int = 5000) -> FirewallStatus:
    """Inspect active network profile & inbound firewall rules for the current OS."""
    target_exe = exe_path or sys.executable
    if sys.platform.startswith("win"):
        probe = _query_windows_probe()
        if not probe:
            return FirewallStatus(supported=True, summary="")
        return parse_windows_network_state(json.dumps(probe), target_exe, port=port)

    if sys.platform.startswith("linux"):
        ufw_active = False
        firewalld_active = False
        try:
            ufw_conf = Path("/etc/ufw/ufw.conf")
            if ufw_conf.exists() and re.search(r"^\s*ENABLED\s*=\s*yes\b", ufw_conf.read_text(encoding="utf-8", errors="ignore"), re.M | re.I):
                ufw_active = True
            elif _run_hidden(["systemctl", "is-active", "ufw"], timeout=1.5).strip() == "active":
                ufw_active = True
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            if _run_hidden(["firewall-cmd", "--state"], timeout=1.5).strip() == "running":
                firewalld_active = True
        except (OSError, subprocess.SubprocessError):
            pass
        return parse_linux_firewall_state(ufw_active=ufw_active, firewalld_active=firewalld_active)

    return FirewallStatus(supported=False)


def build_netsh_allow_command(exe_path: str, profiles: str = "private,public") -> str:
    """Construct the PowerShell script used via UAC to add an idempotent LocalDrop firewall rule."""
    safe_exe = exe_path.replace("'", "''")
    return (
        f"netsh advfirewall firewall delete rule name='LocalDrop' program='{safe_exe}' | Out-Null; "
        f"netsh advfirewall firewall delete rule name='localdrop' program='{safe_exe}' | Out-Null; "
        f"netsh advfirewall firewall add rule name='LocalDrop' dir=in action=allow "
        f"program='{safe_exe}' profile={profiles} enable=yes | Out-Null"
    )


def allow_firewall_windows_elevated(exe_path: str | None = None, profiles: str = "private,public") -> bool:
    """Prompt UAC on Windows to allow the running executable through Windows Firewall."""
    if not sys.platform.startswith("win"):
        return False
    target = str(Path(exe_path or sys.executable).resolve())
    script = build_netsh_allow_command(target, profiles=profiles)
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    params = f"-NoProfile -WindowStyle Hidden -EncodedCommand {encoded}"
    res = ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", params, None, 0)
    return int(res) > 32


def open_windows_network_settings() -> bool:
    """Open Windows Network & Internet settings page."""
    if not sys.platform.startswith("win"):
        return False
    try:
        os.startfile("ms-settings:network")  # type: ignore[attr-defined]
        return True
    except OSError:
        return False


def _probe_http(url: str, self_test_nonce: str = "", timeout: float = 2.5) -> tuple[bool, str]:
    headers = {"X-LocalDrop-SelfTest": self_test_nonce} if self_test_nonce else {}
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(4096).decode("utf-8", errors="replace")
            if resp.status == 200 and "LocalDrop" in body:
                return True, f"HTTP {resp.status} OK"
            return False, f"Unexpected HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return False, str(getattr(exc, "reason", exc))


def run_connection_self_test(
    ip: str,
    port: int,
    token: str,
    self_test_nonce: str = "",
    timeout: float = 2.5,
) -> SelfTestResult:
    """Check both loopback (127.0.0.1) and the selected LAN IP from this PC without logging the token."""
    loop_ok, loop_detail = _probe_http(f"http://127.0.0.1:{port}/?token={token}", self_test_nonce, timeout)
    lan_ok, lan_detail = _probe_http(f"http://{ip}:{port}/?token={token}", self_test_nonce, timeout)

    if loop_ok and lan_ok:
        summary = f"PC self-test passed (loopback & {ip}:{port} both responded)."
        next_step = (
            "The server is working on this PC. If your phone still times out, check the firewall banner "
            "above or open 'Can't open the page?' below."
        )
    elif loop_ok and not lan_ok:
        summary = f"Loopback works, but {ip}:{port} failed on this PC ({lan_detail})."
        next_step = "Click 'Refresh address', pick another IP from the address list, or check VPN/security software."
    else:
        summary = f"Local server did not respond on 127.0.0.1:{port} ({loop_detail})."
        next_step = "Restart LocalDrop or check localdrop.log for startup errors."

    return SelfTestResult(
        loopback_ok=loop_ok,
        lan_ok=lan_ok,
        loopback_detail=loop_detail,
        lan_detail=lan_detail,
        summary=summary,
        next_step=next_step,
    )
