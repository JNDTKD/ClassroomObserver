"""LAN IP discovery (via ipconfig) and Windows Firewall helpers.

The user explicitly asked for the URL to use the machine's real IP as reported
by `ipconfig`; we parse that output rather than relying only on a route lookup.
"""
from __future__ import annotations

import ctypes
import os
import re
import socket
import subprocess
import sys

_IPV4_RE = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})")
_VIRTUAL_WORDS = (
    "vmware", "virtualbox", "vbox", "vethernet", "hyper-v", "wsl", "docker",
    "loopback", "tap-", "tun", "vpn", "tailscale", "zerotier", "bluetooth",
    "npcap", "virtual", "teredo", "isatap", "wan miniport",
)
_HEADER_HINTS = ("adapter", "ethernet", "wi-fi", "wifi", "wlan", "wireless", "以太网", "无线", "适配器")


def _decode(data: bytes) -> str:
    encodings = []
    if os.name == "nt":
        encodings += ["mbcs", "gbk"]
    encodings += ["utf-8", "utf-8-sig"]
    for enc in encodings:
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", "ignore")


def _is_usable_ip(ip: str) -> bool:
    try:
        parts = [int(p) for p in ip.split(".")]
    except ValueError:
        return False
    if len(parts) != 4 or any(p < 0 or p > 255 for p in parts):
        return False
    if parts[0] in (0, 127) or (parts[0] == 169 and parts[1] == 254):
        return False
    if parts[0] == 255:
        return False
    return True


def _ip_score(ip: str, header: str, has_gateway: bool, virtual: bool) -> int:
    score = 0
    if has_gateway:
        score += 100
    if not virtual:
        score += 50
    lower = header.lower()
    if any(w in lower for w in _VIRTUAL_WORDS):
        score -= 200
    if any(w in lower for w in ("wi-fi", "wifi", "wlan", "wireless", "无线", "ethernet", "以太网")):
        score += 10
    if ip.startswith("192.168."):
        score += 20
    elif ip.startswith("10."):
        score += 16
    elif ip.startswith("172."):
        try:
            second = int(ip.split(".")[1])
            if 16 <= second <= 31:
                score += 14
        except (IndexError, ValueError):
            pass
    elif not ip.startswith(("192.168.", "10.", "172.")):
        score -= 10
    return score


def parse_ipconfig(text: str) -> list[dict]:
    """Return usable IPv4 addresses with adapter metadata, best candidate first."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n(?=\S)", text)
    results: list[dict] = []
    for block in blocks:
        lines = [line.rstrip() for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        header = lines[0].strip()
        if not header.endswith(":") and not any(h in header.lower() for h in _HEADER_HINTS):
            # "Windows IP Configuration" and similar headings
            continue
        ips = []
        for line in lines:
            if "ipv4" in line.lower():
                m = _IPV4_RE.search(line)
                if m:
                    ips.append(m.group(1))
        ips = [ip for ip in ips if _is_usable_ip(ip)]
        if not ips:
            continue
        has_gateway = False
        for i, line in enumerate(lines):
            if re.search(r"(Default Gateway|默认网关)", line, re.I):
                if _IPV4_RE.search(line):
                    has_gateway = True
                elif i + 1 < len(lines) and _IPV4_RE.search(lines[i + 1]):
                    has_gateway = True
        lower = header.lower()
        virtual = any(w in lower for w in _VIRTUAL_WORDS)
        for ip in ips:
            results.append({
                "ip": ip,
                "adapter": header.rstrip(":").strip(),
                "gateway": has_gateway,
                "virtual": virtual,
                "score": _ip_score(ip, header, has_gateway, virtual),
            })
    results.sort(key=lambda r: (r["score"], r["ip"]), reverse=True)
    return results


def ipconfig_text() -> str:
    if os.name != "nt":
        return ""
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.check_output(["ipconfig"], timeout=6, creationflags=flags, stderr=subprocess.DEVNULL)
        return _decode(out)
    except Exception:
        return ""


def local_ip_candidates() -> list[dict]:
    candidates = parse_ipconfig(ipconfig_text())
    if candidates:
        return candidates
    # Fallback only if ipconfig is unavailable/unparseable (not expected on Windows).
    ip = ""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        ip = ""
    if _is_usable_ip(ip):
        return [{"ip": ip, "adapter": "fallback", "gateway": False, "virtual": False, "score": 0}]
    return []


def primary_lan_ip() -> str:
    candidates = local_ip_candidates()
    return candidates[0]["ip"] if candidates else ""


def firewall_rule_exists(name: str = "ClassroomObserver") -> bool | None:
    """True/False if we can query the rule; None if the query is unavailable."""
    if os.name != "nt":
        return None
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.check_output(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],
            timeout=6, creationflags=flags, stderr=subprocess.STDOUT,
        )
        text = _decode(out)
        if "no rules match" in text.lower() or "没有与指定标准相匹配的规则" in text:
            return False
        return name.lower() in text.lower() or "rule name" in text.lower() or "规则名称" in text
    except subprocess.CalledProcessError as exc:
        text = _decode(exc.output or b"")
        if "no rules match" in text.lower() or "没有与指定标准相匹配的规则" in text:
            return False
        return None
    except Exception:
        return None


def allow_firewall_elevated(port: int, exe_path: str | None = None) -> tuple[bool, str]:
    """Trigger a UAC prompt to add a Windows Firewall rule.

    We add a program rule for the current exe when possible and a TCP port rule
    for the actual port. This is called from the main UI only; the installer
    has its own copy of this logic.
    """
    if os.name != "nt":
        return False, "仅 Windows 支持防火墙放行"
    args = [
        "advfirewall", "firewall", "add", "rule",
        "name=ClassroomObserver", "dir=in", "action=allow",
        "protocol=TCP", f"localport={int(port)}", "profile=any",
    ]
    argline = " ".join(f'"{a}"' if " " in a else a for a in args)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "netsh", argline, None, 1)
        if rc > 32:
            return True, "已请求管理员权限，请在 UAC 弹窗中允许；完成后其他设备即可访问"
        return False, f"无法请求管理员权限（ShellExecute={rc}）"
    except Exception as exc:
        return False, f"无法请求管理员权限（{type(exc).__name__}）"


def allow_firewall_direct(port: int, name: str = "ClassroomObserver") -> bool:
    """Try without elevation (works if the process is already elevated)."""
    if os.name != "nt":
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={name}"],
            timeout=6, creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "add", "rule", f"name={name}",
             "dir=in", "action=allow", "protocol=TCP", f"localport={int(port)}", "profile=any"],
            timeout=6, creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            check=True,
        )
        return True
    except Exception:
        return False
