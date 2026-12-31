from __future__ import annotations

import copy
import os
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .util import APP_HOME, ROOT, mask_url, read_json, write_json_atomic


def _writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".co_write_test_{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:
        return False


def _under_program_files(path: Path) -> bool:
    try:
        target = str(path.resolve()).lower().rstrip("\\/")
    except Exception:
        target = str(path).lower().rstrip("\\/")
    for key in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(key)
        if base:
            base = base.lower().rstrip("\\/")
            if target == base or target.startswith(base + os.sep):
                return True
    return False


def _default_data_dir() -> Path:
    """Choose a writable data directory.

    Portable/local installs keep data next to the exe (``data/``). When the
    app is installed under Program Files, that directory is read-only, so use
    the user's LocalAppData (and fall back to the profile / ProgramData if the
    environment restricts LocalAppData). ``CO_DATA_DIR`` always wins.
    """
    env = os.environ.get("CO_DATA_DIR")
    if env:
        return Path(env)
    if not getattr(sys, "frozen", False):
        return APP_HOME / "data"
    exe_data = APP_HOME / "data"
    if exe_data.exists() and _writable_dir(exe_data):
        return exe_data
    if not _under_program_files(APP_HOME) and _writable_dir(exe_data):
        return exe_data
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    profile = os.environ.get("USERPROFILE") or str(Path.home())
    candidates = [
        Path(local) / "ClassroomObserverData",
        Path(profile) / "ClassroomObserverData",
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "ClassroomObserverData",
    ]
    for candidate in candidates:
        if _writable_dir(candidate):
            return candidate
    return Path(local) / "ClassroomObserverData"


DATA_DIR = _default_data_dir()
UPLOAD_DIR = DATA_DIR / "uploads"
EVIDENCE_DIR = DATA_DIR / "evidence"
CONFIG_PATH = DATA_DIR / "config.json"
DB_PATH = DATA_DIR / "observer.db"
MODELS_DIR = Path(os.environ.get("CO_MODELS_DIR", ROOT / "models"))
SAMPLE_VIDEO = ROOT / "assets" / "samples" / "classroom.mp4"
REAL_SAMPLE_VIDEO = ROOT / "assets" / "samples" / "classroom_real.mp4"
STATIC_DIR = ROOT / "static"

_lock = threading.RLock()


def sample_seats() -> list[dict]:
    """Four seats matching the bundled CC BY 4.0 classroom sample video."""
    return [
        {"id": "R1S1", "label": "1排1座", "row": 1, "col": 1, "x1": 0.10, "y1": 0.48, "x2": 0.27, "y2": 0.87},
        {"id": "R1S2", "label": "1排2座", "row": 1, "col": 2, "x1": 0.585, "y1": 0.48, "x2": 0.75, "y2": 0.87},
        {"id": "R2S1", "label": "2排1座", "row": 2, "col": 1, "x1": 0.22, "y1": 0.39, "x2": 0.39, "y2": 0.73},
        {"id": "R2S2", "label": "2排2座", "row": 2, "col": 2, "x1": 0.42, "y1": 0.39, "x2": 0.58, "y2": 0.74},
    ]


DEFAULT_CONFIG = {
    "version": 1,
    "source": {
        "type": "sample",          # sample | sample_real | file | rtsp | webcam
        "path": "assets/samples/classroom.mp4",
        "rtsp_url": "",
        "webcam_index": 0,
        "loop": False,
        "speed": 1.0,
    },
    "analysis": {
        "sensitivity": "medium",    # low | medium | high
        "fps": 5.0,
        "audio_enabled": True,
        "offline_accelerated": True,
        "alerts_enabled": True,
        "event_min_seconds": 3.0,
        "event_cooldown_seconds": 20.0,
        "mouth_active_range": 0.14,
        "head_turn_threshold": 0.22,
        "pair_center_max_distance": 0.30,
        "quiet_grace_seconds": 1.6,
        "evidence_hold_seconds": 180.0,
        "seat_name_display": False,
        # 0 = automatic (min(logical CPUs, 8, seats)); one worker per fixed
        # row/column-ordered seat group, each with an independent model stack.
        "parallel_workers": 0,
        "parallel_axis": "auto",   # auto | row | col
    },
    "seats": sample_seats(),
    "privacy": {
        "blur_faces": True,
        "save_snapshot_on_confirm": True,
        "retention_days": 7,
    },
    "seewo": {
        "overlay_enabled": True,
        "only_when_seewo": False,
        "sound_on_alert": False,
        "hotkey": "Ctrl+Alt+Shift+O",
    },
}

SENSITIVITY = {
    "low": {
        "event_min_seconds": 4.0,
        "event_cooldown_seconds": 30.0,
        "mouth_active_range": 0.20,
        "head_turn_threshold": 0.28,
        "pair_center_max_distance": 0.28,
    },
    "medium": {
        "event_min_seconds": 3.0,
        "event_cooldown_seconds": 20.0,
        "mouth_active_range": 0.14,
        "head_turn_threshold": 0.22,
        "pair_center_max_distance": 0.30,
    },
    "high": {
        "event_min_seconds": 2.2,
        "event_cooldown_seconds": 15.0,
        "mouth_active_range": 0.10,
        "head_turn_threshold": 0.16,
        "pair_center_max_distance": 0.32,
    },
}


def ensure_dirs() -> None:
    for directory in (DATA_DIR, UPLOAD_DIR, EVIDENCE_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _sanitize_seats(seats) -> list[dict]:
    cleaned: list[dict] = []
    seen: set[str] = set()
    for i, item in enumerate(seats or []):
        if not isinstance(item, dict):
            continue
        try:
            x1, y1, x2, y2 = (float(item[k]) for k in ("x1", "y1", "x2", "y2"))
        except (KeyError, TypeError, ValueError):
            continue
        x1, x2 = sorted((max(0.0, min(1.0, x1)), max(0.0, min(1.0, x2))))
        y1, y2 = sorted((max(0.0, min(1.0, y1)), max(0.0, min(1.0, y2))))
        if x2 - x1 < 0.025 or y2 - y1 < 0.045:
            continue
        sid = str(item.get("id") or f"R{int(item.get('row', 1))}S{int(item.get('col', i + 1))}")
        sid = "".join(ch for ch in sid if ch.isalnum() or ch in "-_")[:24] or f"S{i + 1}"
        if sid in seen:
            sid = f"{sid}-{i + 1}"
        seen.add(sid)
        try:
            row = int(item.get("row", 1))
            col = int(item.get("col", i + 1))
        except (TypeError, ValueError):
            row, col = 1, i + 1
        label = str(item.get("label") or f"{row}排{col}座")[:40]
        cleaned.append({"id": sid, "label": label, "row": row, "col": col,
                        "x1": round(x1, 4), "y1": round(y1, 4), "x2": round(x2, 4), "y2": round(y2, 4)})
    return cleaned


def validate_config(cfg: dict) -> dict:
    cfg = _deep_merge(DEFAULT_CONFIG, cfg or {})
    src = cfg["source"]
    if src.get("type") not in ("sample", "sample_real", "file", "rtsp", "webcam"):
        src["type"] = "sample"
    src["type"] = src["type"]
    src["loop"] = bool(src.get("loop", False))
    try:
        src["speed"] = max(0.25, min(4.0, float(src.get("speed", 1.0))))
    except (TypeError, ValueError):
        src["speed"] = 1.0
    src["rtsp_url"] = str(src.get("rtsp_url") or "").strip()
    src["path"] = str(src.get("path") or "").strip()
    try:
        src["webcam_index"] = int(src.get("webcam_index", 0))
    except (TypeError, ValueError):
        src["webcam_index"] = 0

    a = cfg["analysis"]
    sense = a.get("sensitivity", "medium")
    if sense not in SENSITIVITY:
        sense = "medium"
    a["sensitivity"] = sense
    # Sensitivity is the single source of truth for thresholds. Custom values are
    # overwritten on purpose; this keeps the UI simple and reproducible.
    a.update(SENSITIVITY[sense])
    try:
        a["fps"] = max(2.0, min(8.0, float(a.get("fps", 5.0))))
    except (TypeError, ValueError):
        a["fps"] = 5.0
    for key in ("event_min_seconds", "event_cooldown_seconds", "quiet_grace_seconds", "evidence_hold_seconds"):
        try:
            a[key] = max(0.5, float(a.get(key, 3.0)))
        except (TypeError, ValueError):
            a[key] = DEFAULT_CONFIG["analysis"][key]
    for key in ("mouth_active_range", "head_turn_threshold", "pair_center_max_distance"):
        try:
            a[key] = max(0.02, min(1.0, float(a.get(key, 0.2))))
        except (TypeError, ValueError):
            a[key] = DEFAULT_CONFIG["analysis"][key]
    a["audio_enabled"] = bool(a.get("audio_enabled", True))
    a["offline_accelerated"] = bool(a.get("offline_accelerated", True))
    a["alerts_enabled"] = bool(a.get("alerts_enabled", True))
    a["seat_name_display"] = bool(a.get("seat_name_display", False))
    try:
        a["parallel_workers"] = max(0, min(32, int(a.get("parallel_workers", 0))))
    except (TypeError, ValueError):
        a["parallel_workers"] = 0
    if a.get("parallel_axis") not in ("auto", "row", "col"):
        a["parallel_axis"] = "auto"

    cfg["seats"] = _sanitize_seats(cfg.get("seats"))
    p = cfg["privacy"]
    p["blur_faces"] = bool(p.get("blur_faces", True))
    p["save_snapshot_on_confirm"] = bool(p.get("save_snapshot_on_confirm", True))
    try:
        p["retention_days"] = max(1, min(90, int(p.get("retention_days", 7))))
    except (TypeError, ValueError):
        p["retention_days"] = 7
    s = cfg["seewo"]
    s["overlay_enabled"] = bool(s.get("overlay_enabled", True))
    s["only_when_seewo"] = bool(s.get("only_when_seewo", False))
    s["sound_on_alert"] = bool(s.get("sound_on_alert", False))
    s["hotkey"] = str(s.get("hotkey") or "Ctrl+Alt+Shift+O")
    return cfg


def load_config() -> dict:
    with _lock:
        raw = read_json(CONFIG_PATH, None)
        if raw is None:
            cfg = validate_config(DEFAULT_CONFIG)
            save_config(cfg)
            return cfg
        return validate_config(raw)


def save_config(cfg: dict) -> dict:
    with _lock:
        cfg = validate_config(cfg)
        ensure_dirs()
        write_json_atomic(CONFIG_PATH, cfg)
        return cfg


def update_config(patch: dict) -> dict:
    with _lock:
        current = load_config()
        merged = _deep_merge(current, patch or {})
        return save_config(merged)


def resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    # Uploads live under APP_HOME; bundled samples live under ROOT (_MEIPASS in
    # a frozen build). Prefer an existing file, otherwise fall back to ROOT.
    for base in (APP_HOME, ROOT):
        candidate = base / path
        if candidate.exists():
            return candidate
    return ROOT / path


def source_path(cfg: dict) -> Path | None:
    src = cfg["source"]
    if src["type"] == "sample":
        return SAMPLE_VIDEO
    if src["type"] == "sample_real":
        return REAL_SAMPLE_VIDEO
    if src["type"] == "file":
        return resolve_path(src["path"]) if src["path"] else None
    return None


def source_label(cfg: dict) -> str:
    src = cfg["source"]
    if src["type"] == "sample":
        return "示例视频（演示）"
    if src["type"] == "sample_real":
        return "真实教室示例（低清晰度，演示）"
    if src["type"] == "file":
        name = Path(src["path"]).name
        if name == "talking_pair_demo.mp4":
            return "双人对话模拟（演示，非课堂）"
        return f"视频文件：{name}"
    if src["type"] == "rtsp":
        return "RTSP 摄像头"
    return f"本机摄像头 #{src.get('webcam_index', 0)}"


def source_uri(cfg: dict) -> str | int | None:
    src = cfg["source"]
    if src["type"] == "sample":
        return str(SAMPLE_VIDEO)
    if src["type"] == "sample_real":
        return str(REAL_SAMPLE_VIDEO)
    if src["type"] == "file":
        path = source_path(cfg)
        return str(path) if path else None
    if src["type"] == "rtsp":
        return src.get("rtsp_url") or None
    if src["type"] == "webcam":
        return int(src.get("webcam_index", 0))
    return None


def masked_source(cfg: dict) -> str:
    src = cfg["source"]
    if src["type"] == "rtsp":
        return mask_url(src.get("rtsp_url") or "")
    return source_label(cfg)


def safe_rtsp_host(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except Exception:
        return ""


def public_config(cfg: dict) -> dict:
    """Config for the local teacher UI. Keep it local-only; credentials stay in the request."""
    return copy.deepcopy(cfg)


def config_for_overlay(cfg: dict) -> dict:
    return {"seewo": copy.deepcopy(cfg.get("seewo", {})),
            "analysis": {"alerts_enabled": cfg.get("analysis", {}).get("alerts_enabled", True)}}
