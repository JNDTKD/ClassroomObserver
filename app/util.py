from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

if getattr(sys, "frozen", False):
    # PyInstaller: resources live in _MEIPASS (_internal for --onedir); user
    # data/config/uploads live next to the exe so they remain writable.
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    APP_HOME = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parents[1]
    APP_HOME = ROOT


def now_local() -> datetime:
    return datetime.now().astimezone()


def iso_now() -> str:
    return now_local().isoformat(timespec="seconds")


def fmt_clock(ts: float | None) -> str:
    if ts is None:
        return ""
    try:
        return datetime.fromtimestamp(ts).astimezone().strftime("%H:%M:%S")
    except (OSError, OverflowError, ValueError):
        return "--:--:--"


def safe_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def mask_url(value: str) -> str:
    """Hide credentials in RTSP/HTTP URLs for logs and status messages."""
    if not value or "://" not in value:
        return value
    try:
        parts = urlsplit(value)
        if parts.username or parts.password:
            host = parts.hostname or ""
            if parts.port:
                host = f"{host}:{parts.port}"
            netloc = f"{parts.username}:****@{host}" if parts.username else f"****@{host}"
            return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        pass
    return re.sub(r"(rtsp|rtmp|http|https)://[^/@\s]+@", r"\1://****@", value)


def sanitize_filename(name: str) -> str:
    name = Path(name or "video.mp4").name
    name = re.sub(r"[^A-Za-z0-9._\-一-龥 ]+", "_", name).strip(" .")
    if not name:
        name = "video.mp4"
    if len(name) > 100:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:80] + ("." + ext if dot else "")) if dot else name[:100]
    return name


def write_json_atomic(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
