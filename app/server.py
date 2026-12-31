from __future__ import annotations

import copy
import json
import logging
import mimetypes
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import EASTER_EGG_VERSION, WEB_VERSION, __version__
from .auth import AuthManager, normalize_ip
from .config import (APP_HOME, DATA_DIR, STATIC_DIR, UPLOAD_DIR, sample_seats, save_config, validate_config)
from .network import allow_firewall_elevated, firewall_rule_exists, local_ip_candidates, primary_lan_ip
from .pairing import build_pairing_payload, qr_svg
from .pipeline import Pipeline
from .store import Store
from .util import mask_url, sanitize_filename

log = logging.getLogger("classroom.http")


def _seewo_running() -> bool:
    if os.name != "nt":
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for exe in ("EasiNote.exe", "EasiNote5.exe"):
            out = subprocess.check_output(
                ["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH"],
                timeout=2, creationflags=flags, stderr=subprocess.DEVNULL,
            )
            text = out.decode("mbcs", "ignore") if os.name == "nt" else out.decode("utf-8", "ignore")
            if exe.lower() in text.lower():
                return True
    except Exception:
        return False
    return False


class AppState:
    def __init__(self, store: Store, pipeline: Pipeline, cfg: dict,
                 host: str = "127.0.0.1", port: int = 0):
        self.store = store
        self.pipeline = pipeline
        self.cfg = cfg
        self.host = host
        self.port = int(port or 0)
        self.auth = AuthManager(DATA_DIR / "auth.db")
        try:
            self.auth.cleanup()
        except Exception:
            pass
        self.lock = threading.RLock()
        self._seewo_cache = (0.0, False)
        self._ip_cache = (0.0, [])
        self._fw_cache = (0.0, None)

    def seewo_running(self) -> bool:
        now = time.time()
        if now - self._seewo_cache[0] < 3.0:
            return self._seewo_cache[1]
        value = _seewo_running()
        self._seewo_cache = (now, value)
        return value

    def api_info(self) -> dict:
        """Discovery document for future Android / mobile clients."""
        return {
            "ok": True,
            "api_version": "v1",
            "app_version": __version__,
            "web_version": WEB_VERSION,
            "easter_egg_version": EASTER_EGG_VERSION,
            "name": "课堂观察助手",
            "auth": {
                "type": "login",
                "mode": "管理员名称/密码 或 邀请码",
                "session_header": "Authorization: Bearer <token> (或 X-Session-Token)",
                "cookie": "co_session",
                "login": "POST /api/v1/auth/login",
                "invite_login": "POST /api/v1/auth/invite",
                "pair_login": "POST /api/v1/auth/pair (一次性配对码换教师 token)",
                "setup": "POST /api/v1/auth/setup (仅首次)",
                "auto_login": "勾选自动登录：14 天、绑定同一 IP；否则 12 小时浏览器会话",
                "note": "局域网设备必须登录；本机 127.0.0.1 的内部学生窗口/悬浮窗走本机免登录通道。首次访问先设置管理员名称和密码。",
            },
            "capabilities": {
                "state": True, "events": True, "review": True, "alerts": True, "session": True,
                "student_status": True, "clean_live": True, "clean_mjpeg": True,
                "login": True, "invite_codes": True, "auto_login": True,
                "qr_pairing": True,
                "auto_calibration": True,
                "android_reserved": True,
            },
            "endpoints": {
                "info": "/api/v1/info",
                "health": "/api/v1/health",
                "auth_status": "GET /api/v1/auth/status",
                "auth_setup": "POST /api/v1/auth/setup",
                "auth_login": "POST /api/v1/auth/login",
                "auth_invite": "POST /api/v1/auth/invite",
                "auth_pair": "POST /api/v1/auth/pair",
                "pairing_create": "POST /api/v1/pairing (管理员；一次性二维码)",
                "auth_logout": "POST /api/v1/auth/logout",
                "invites": "GET/POST /api/v1/invites",
                "invite_revoke": "POST /api/v1/invites/{id}/revoke",
                "auto_calibration": "POST /api/v1/calibration/auto",
                "teacher_state": "/api/v1/state",
                "student_state": "/api/v1/student",
                "live_clean": "/api/v1/live.jpg?clean=1",
                "live_annotated": "/api/v1/live.jpg",
                "mjpeg_clean": "/api/v1/stream.mjpg?clean=1",
                "mjpeg_annotated": "/api/v1/stream.mjpg",
                "events": "/api/v1/events",
                "review": "POST /api/v1/events/{id}/review",
                "start": "POST /api/v1/session/start",
                "stop": "POST /api/v1/session/stop",
                "alerts": "POST /api/v1/alerts",
            },
            "android_note": "Android 预留：优先使用 /api/v1/*；先 POST /api/v1/auth/login 或 /invite 获取 token（放 Authorization: Bearer 或 X-Session-Token），再访问 /api/v1/student 与 clean 媒体流；admin 可管理邀请码，teacher 仅查看/确认/暂停/开始/停止。详见 docs/ANDROID_API.md。",
        }

    def student_state(self) -> dict:
        """Minimal monitoring status for the native student-mode window/Android.

        Intentionally excludes event cards, account credentials, RTSP config
        and teacher-only settings.
        """
        st = self.pipeline.state()
        return {
            "ok": True,
            "api_version": "v1",
            "app_version": __version__,
            "running": st["running"],
            "alerts_enabled": st["alerts_enabled"],
            "session": {
                "elapsed_seconds": st["session"]["elapsed_seconds"],
                "started_at": st["session"]["started_at"],
                "ended_at": st["session"]["ended_at"],
            },
            "source": {
                "label": st["source"].get("label", ""),
                "connected": st["source"].get("connected", False),
                "error": st["source"].get("error", ""),
                "ended": st["source"].get("ended", False),
            },
            "audio": {
                "mode": st["audio"].get("mode", "idle"),
                "speech": bool(st["audio"].get("speech", False)),
                "available": st["audio"].get("available"),
                "reason": st["audio"].get("reason", ""),
            },
            "model_ready": st["model_ready"],
            "vision_error": st["vision_error"],
            "last_error": st["last_error"],
            "ended_reason": st["ended_reason"],
            "seats_count": st["seats_count"],
            "server_time": time.time(),
        }

    def network_info(self) -> dict:
        """Real LAN address/port for the UI.

        The IP is obtained from `ipconfig` (see app.network); if the server is
        bound to 127.0.0.1 the LAN URL is disabled. LAN access now goes through
        the web login (no access code in the URL): http://<ip>:<port>/.
        """
        now = time.time()
        if now - self._ip_cache[0] > 8.0:
            try:
                candidates = local_ip_candidates()
            except Exception:
                candidates = []
            self._ip_cache = (now, candidates)
        candidates = self._ip_cache[1]
        host = (self.host or "127.0.0.1").strip()
        lan_enabled = host not in ("127.0.0.1", "localhost", "::1")
        if lan_enabled:
            if host in ("0.0.0.0", "::", ""):
                lan_ip = candidates[0]["ip"] if candidates else ""
            else:
                lan_ip = host
        else:
            lan_ip = ""
        port = self.port
        lan_url = ""
        if lan_enabled and lan_ip and port:
            lan_url = f"http://{lan_ip}:{port}/"
        local_url = f"http://127.0.0.1:{port}/" if port else ""
        firewall = "unknown"
        if lan_enabled:
            if now - self._fw_cache[0] > 20.0:
                try:
                    status = firewall_rule_exists()
                except Exception:
                    status = None
                self._fw_cache = (now, status)
            status = self._fw_cache[1]
            firewall = "allowed" if status is True else "unknown"
        return {
            "host": host,
            "port": port,
            "lan_enabled": lan_enabled,
            "lan_ip": lan_ip,
            "lan_ips": [c["ip"] for c in candidates],
            "adapters": [{"ip": c["ip"], "adapter": c["adapter"]} for c in candidates[:6]],
            "lan_url": lan_url,
            "local_url": local_url,
            "login_required": True,
            "firewall": firewall,
        }

    def apply_config_patch(self, patch: dict) -> dict:
        with self.lock:
            if self.pipeline.running:
                raise RuntimeError("请先停止观察再修改设置")
            old = copy.deepcopy(self.cfg)
            merged = copy.deepcopy(old)
            for key in ("source", "analysis", "privacy", "seewo"):
                if key in patch and isinstance(patch[key], dict):
                    merged[key] = {**merged.get(key, {}), **patch[key]}
            if "seats" in patch:
                merged["seats"] = patch["seats"]
            new = validate_config(merged)
            def _source_identity(cfg: dict) -> tuple:
                src = cfg.get("source", {})
                return (src.get("type"), src.get("path"), src.get("rtsp_url"), src.get("webcam_index"))
            source_changed = _source_identity(old) != _source_identity(new)
            if source_changed and "seats" not in patch:
                if new["source"]["type"] == "sample":
                    new["seats"] = sample_seats()
                else:
                    new["seats"] = []
                new = validate_config(new)
            save_config(new)
            self.cfg = new
            self.pipeline.set_config(new, reset_preview=source_changed)
            return {"config": new, "source_changed": source_changed,
                    "needs_calibration": not bool(new["seats"])}

    def set_alerts(self, enabled: bool) -> dict:
        with self.lock:
            self.cfg["analysis"]["alerts_enabled"] = bool(enabled)
            self.cfg = validate_config(self.cfg)
            save_config(self.cfg)
            self.pipeline.set_alerts_enabled(bool(enabled))
            return self.cfg

    def state(self) -> dict:
        p = self.pipeline.state()
        session_id = p["session"]["id"]
        events = self.store.list_events(session_id=session_id, limit=100) if session_id else []
        pending = self.store.pending_count(session_id) if session_id else 0
        stats = self.store.session_stats(session_id) if session_id else {
            "pending": 0, "confirmed": 0, "false_positive": 0, "ignored": 0, "total": 0}
        with self.lock:
            cfg = copy.deepcopy(self.cfg)
        return {
            **p,
            "events": events,
            "pending_count": pending,
            "stats": stats,
            "config": cfg,
            "seewo_running": self.seewo_running(),
            "network": self.network_info(),
            "version": __version__,
            "web_version": WEB_VERSION,
            "easter_egg_version": EASTER_EGG_VERSION,
            "server_time": time.time(),
            "data_dir": str(DATA_DIR),
        }

    def overlay_state(self) -> dict:
        p = self.pipeline.state()
        session_id = p["session"]["id"]
        pending = self.store.pending_count(session_id) if session_id else 0
        latest = self.store.latest_pending(session_id) if session_id and p["alerts_enabled"] else None
        with self.lock:
            seewo_cfg = copy.deepcopy(self.cfg.get("seewo", {}))
        return {
            "running": p["running"],
            "session_id": session_id,
            "pending_count": pending if p["alerts_enabled"] else 0,
            "latest": latest,
            "alerts_enabled": p["alerts_enabled"],
            "seewo_running": self.seewo_running(),
            "audio_mode": p["audio"].get("mode"),
            "audio_speech": p["audio"].get("speech"),
            "ended_reason": p.get("ended_reason"),
            "last_error": p.get("last_error"),
            "network": self.network_info(),
            "only_when_seewo": bool(seewo_cfg.get("only_when_seewo", False)),
            "sound_on_alert": bool(seewo_cfg.get("sound_on_alert", False)),
            "hotkey": seewo_cfg.get("hotkey", "Ctrl+Alt+Shift+O"),
        }


class Handler(BaseHTTPRequestHandler):
    server_version = "ClassroomObserver/0.1"
    protocol_version = "HTTP/1.1"

    @property
    def app(self) -> AppState:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, fmt, *args):  # noqa: A003
        log.debug("%s - %s", self.address_string(), fmt % args)

    # -------------------------------------------------------------- helpers
    def _send(self, status: int, body: bytes, content_type: str, headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        for cookie in getattr(self, "_set_cookies", []):
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def _json(self, data, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json({"ok": False, "error": message}, status=status)

    def _redirect(self, location: str, status: int = 302) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        for cookie in getattr(self, "_set_cookies", []):
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    # ----------------------------------------------------- login / sessions
    def _is_local(self) -> bool:
        addr = (self.client_address or ("", 0))[0]
        return addr in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _client_ip(self) -> str:
        return normalize_ip((self.client_address or ("", 0))[0])

    def _token_from_request(self) -> str:
        auth = self.headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        header = self.headers.get("X-Session-Token") or ""
        if header:
            return header.strip()
        cookie = self.headers.get("Cookie") or ""
        for part in cookie.split(";"):
            key, _, value = part.strip().partition("=")
            if key == "co_session":
                return value.strip()
        return ""

    def _begin_request(self) -> None:
        self._set_cookies: list[str] = []
        self._session: dict | None = None
        self._session_token = self._token_from_request()
        self._local = self._is_local()
        if self._session_token:
            try:
                self._session = self.app.auth.get_session(self._session_token, self._client_ip())
            except Exception:
                self._session = None
        # Trusted localhost path for the native student window / overlay /
        # tests: localhost without a browser session acts as an internal admin.
        self._internal = bool(self._local and self._session is None)

    def _role(self) -> str | None:
        if self._session:
            return self._session["role"]
        if self._internal:
            return "admin"
        return None

    def _is_admin(self) -> bool:
        return self._role() == "admin"

    def _authenticated(self) -> bool:
        return self._session is not None or self._internal

    def _require_auth(self, path: str) -> bool:
        if self._authenticated():
            return True
        self._error(401, "请先登录（首次访问请先设置管理员名称和密码）")
        return False

    def _set_cookie(self, name: str, value: str, max_age: int | None = None) -> None:
        cookie = f"{name}={value}; Path=/; HttpOnly; SameSite=Lax"
        if max_age and max_age > 0:
            cookie += f"; Max-Age={int(max_age)}"
        self._set_cookies.append(cookie)

    def _clear_cookie(self, name: str) -> None:
        self._set_cookies.append(f"{name}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")

    def _complete_login(self, session: dict) -> None:
        self._set_cookie("co_session", session["token"], max_age=session["max_age"] or None)
        self._json({
            "ok": True,
            "app_version": __version__,
            "web_version": WEB_VERSION,
            "user": {"name": session["name"], "role": session["role"]},
            "auto_login": bool(session["auto_login"]),
            "expires_at": session["expires_at"],
            "first_login_notice": bool(session["first_login_notice"]),
            # Native/mobile clients may store this token and send it as
            # "Authorization: Bearer <token>" or "X-Session-Token".
            "token": session["token"],
        })

    def _auth_status(self) -> dict:
        sess = self._session
        user = None
        if sess:
            user = {
                "name": sess["name"],
                "role": sess["role"],
                "auto_login": bool(sess["auto_login"]),
                "expires_at": sess["expires_at"],
            }
        return {
            "ok": True,
            "app_version": __version__,
            "web_version": WEB_VERSION,
            "setup_required": self.app.auth.setup_required(),
            "authenticated": bool(sess),
            "user": user,
            "first_login_notice": bool(sess and sess.get("first_login_notice")),
            "local": self._is_local(),
        }

    def _serve_login_page(self) -> None:
        target = STATIC_DIR / "login.html"
        if target.exists():
            self._serve_file(target, "text/html; charset=utf-8")
        else:
            self._error(500, "缺少登录页面静态资源 login.html")

    # ------------------------------------------------------------- API auth
    def _handle_auth_get(self, path: str) -> bool:
        if path == "/api/auth/status":
            self._json(self._auth_status())
            return True
        return False

    def _handle_auth_post(self, path: str) -> bool:
        body = self._read_json()
        ip = self._client_ip()
        auto_login = bool(body.get("auto_login", False))
        try:
            if path == "/api/auth/setup":
                session = self.app.auth.setup_admin(str(body.get("name", "")), str(body.get("password", "")), auto_login, ip)
                self._complete_login(session)
                return True
            if path == "/api/auth/login":
                session = self.app.auth.login(str(body.get("name", "")), str(body.get("password", "")), auto_login, ip)
                self._complete_login(session)
                return True
            if path == "/api/auth/invite":
                session = self.app.auth.invite_login(str(body.get("code", "")), str(body.get("name", "")), auto_login, ip)
                self._complete_login(session)
                return True
            if path == "/api/auth/pair":
                session = self.app.auth.pair_login(str(body.get("code", "")), str(body.get("name", "")), auto_login, ip)
                self._complete_login(session)
                return True
            if path == "/api/auth/logout":
                if self._session_token:
                    self.app.auth.logout(self._session_token)
                self._clear_cookie("co_session")
                self._json({"ok": True})
                return True
            if path == "/api/auth/ack-notice":
                if self._session_token:
                    self.app.auth.ack_notice(self._session_token, ip)
                self._json({"ok": True})
                return True
        except RuntimeError as exc:
            self._error(409, str(exc))
            return True
        except PermissionError as exc:
            msg = str(exc)
            self._error(429 if "次数过多" in msg else 401, msg)
            return True
        except ValueError as exc:
            self._error(400, str(exc))
            return True
        return False

    def _read_json(self, max_bytes: int = 4 * 1024 * 1024) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > max_bytes:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("JSON 格式错误") from exc

    def _serve_file(self, path: Path, content_type: str | None = None, download_name: str | None = None) -> None:
        if not path.exists() or not path.is_file():
            self._error(404, "文件不存在")
            return
        data = path.read_bytes()
        ctype = content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        headers = {}
        if download_name:
            headers["Content-Disposition"] = f'attachment; filename="{download_name}"'
        self._send(200, data, ctype, headers)

    def _static(self, rel: str) -> None:
        rel = urllib.parse.unquote(rel).lstrip("/")
        if rel in ("", "index.html"):
            rel = "index.html"
        target = (STATIC_DIR / rel).resolve()
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._error(403, "禁止访问")
            return
        if not target.exists() or not target.is_file():
            self._error(404, "资源不存在")
            return
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif target.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        self._serve_file(target, ctype)

    def _serve_snapshot(self, event_id: str) -> None:
        path = self.app.store.resolve_snapshot(event_id)
        if not path:
            self._error(404, "没有可用的确认快照")
            return
        self._serve_file(path, "image/jpeg")

    # ---------------------------------------------------------------- GET
    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        raw_path = parsed.path
        path = raw_path
        # Stable versioned API for future mobile/Android clients. The teacher
        # web UI keeps using the unversioned paths; both are equivalent.
        if raw_path == "/api/v1/stream.mjpg":
            path = "/stream.mjpg"
        elif raw_path.startswith("/api/v1/"):
            path = "/api/" + raw_path[len("/api/v1/"):]
        query = urllib.parse.parse_qs(parsed.query)
        try:
            self._begin_request()
            if path == "/login":
                if self._session:
                    self._redirect("/")
                else:
                    self._serve_login_page()
                return
            if path in ("/", "/index.html"):
                if self._session:
                    self._static("index.html")
                else:
                    self._serve_login_page()
                return
            if path.startswith("/static/"):
                self._static(path[len("/static/"):])
                return
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if path == "/api/health":
                self._json({"ok": True, "version": __version__, "time": time.time()})
                return
            if path == "/api/info":
                self._json(self.app.api_info())
                return
            if path == "/api/auth/status":
                self._json(self._auth_status())
                return
            # Everything below requires an authenticated browser session or
            # the trusted localhost internal path (student window/overlay).
            if not self._require_auth(path):
                return
            if (path == "/api/config" or path.startswith("/api/invites")) and not self._is_admin():
                self._error(403, "需要管理员权限")
                return
            if path == "/api/student":
                self._json(self.app.student_state())
            elif path == "/api/live.jpg":
                clean = (query.get("clean") or ["0"])[0].lower() in ("1", "true", "yes")
                data = (self.app.pipeline.latest_clean_frame() if clean else self.app.pipeline.latest_frame()) or self.app.pipeline.preview_jpeg
                if not data:
                    self._error(404, "还没有可用的画面")
                    return
                self._send(200, data, "image/jpeg")
            elif path == "/api/state":
                state = self.app.state()
                role = self._role() or "teacher"
                state["client_local"] = bool(self._local)
                state["remote"] = not self._local
                state["can_manage"] = bool(self._is_admin())
                state["first_login_notice"] = bool(self._session and self._session.get("first_login_notice"))
                state["auth"] = {
                    "role": role,
                    "name": (self._session["name"] if self._session else ("本机" if self._internal else "")),
                    "auto_login": bool(self._session and self._session.get("auto_login")),
                    "expires_at": (self._session.get("expires_at") if self._session else None),
                    "internal": bool(self._internal),
                }
                if not self._is_admin():
                    try:
                        state["config"]["source"]["rtsp_url"] = mask_url(state["config"]["source"].get("rtsp_url", ""))
                    except Exception:
                        pass
                self._json(state)
            elif path == "/api/overlay":
                self._json(self.app.overlay_state())
            elif path == "/api/config":
                self._json({"ok": True, "config": copy.deepcopy(self.app.cfg)})
            elif path == "/api/invites":
                self._json({"ok": True, "admin_name": self.app.auth.admin_name(), "invites": self.app.auth.list_invites()})
            elif path == "/api/events":
                sid = (query.get("session_id") or [None])[0]
                if sid is None:
                    sid = self.app.pipeline.session_id
                limit = int((query.get("limit") or ["100"])[0])
                self._json({"ok": True, "events": self.app.store.list_events(session_id=sid, limit=limit)})
            elif path == "/api/events.csv":
                sid = (query.get("session_id") or [self.app.pipeline.session_id or ""])[0]
                csv_text = self.app.store.csv_text(session_id=sid or None)
                filename = "classroom_observer_" + time.strftime("%Y%m%d_%H%M") + ".csv"
                self._send(200, csv_text.encode("utf-8"), "text/csv; charset=utf-8",
                           {"Content-Disposition": f'attachment; filename="{filename}"'})
            elif path.startswith("/api/events/") and path.endswith("/snapshot"):
                event_id = path[len("/api/events/"):-len("/snapshot")].strip("/")
                self._serve_snapshot(urllib.parse.unquote(event_id))
            elif path == "/api/preview.jpg":
                data = self.app.pipeline.preview_jpeg
                if not data:
                    self._error(404, self.app.pipeline.preview_error or "还没有抓拍画面")
                    return
                self._send(200, data, "image/jpeg")
            elif path == "/api/preview":
                data = self.app.pipeline.preview_jpeg
                self._json({"ok": bool(data), "available": bool(data),
                            "error": self.app.pipeline.preview_error, "ts": self.app.pipeline.preview_ts})
            elif path == "/stream.mjpg":
                clean = (query.get("clean") or ["0"])[0].lower() in ("1", "true", "yes")
                self._stream_mjpeg(clean=clean)
            elif path.startswith("/evidence/"):
                self._error(404, "请使用事件快照接口")
            else:
                self._error(404, "接口不存在")
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return
        except Exception as exc:
            log.exception("GET %s failed", path)
            self._error(500, f"服务器内部错误（{type(exc).__name__}）")

    def _stream_mjpeg(self, clean: bool = False) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            while True:
                if not self.app.pipeline.running:
                    break
                frame = self.app.pipeline.latest_clean_frame() if clean else self.app.pipeline.latest_frame()
                if frame:
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(frame)).encode("ascii") + b"\r\n\r\n")
                    self.wfile.write(frame)
                    self.wfile.write(b"\r\n")
                    self.wfile.flush()
                time.sleep(0.12)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            pass
        self.close_connection = True

    # --------------------------------------------------------------- POST
    def do_POST(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        raw_path = parsed.path
        path = raw_path
        if raw_path.startswith("/api/v1/"):
            path = "/api/" + raw_path[len("/api/v1/"):]
        query = urllib.parse.parse_qs(parsed.query)
        try:
            self._begin_request()
            # Login / logout / invite exchanges are public; ack-notice only has
            # an effect when a session token is present.
            if path in ("/api/auth/setup", "/api/auth/login", "/api/auth/invite", "/api/auth/pair",
                        "/api/auth/logout", "/api/auth/ack-notice"):
                if self._handle_auth_post(path):
                    return
            if not self._require_auth(path):
                return
            admin_only = (
                path == "/api/config" or path == "/api/seats" or path == "/api/source/upload"
                or path == "/api/data/clear" or path == "/api/network/allow-firewall"
                or path == "/api/app/quit" or path.startswith("/api/invites")
                or path == "/api/pairing"
                or path == "/api/calibration/auto"
            )
            if admin_only and not self._is_admin():
                self._error(403, "需要管理员权限")
                return
            if path == "/api/pairing":
                body = self._read_json()
                net = self.app.network_info()
                host = str(net.get("lan_ip") or "").strip()
                port = int(net.get("port") or 0)
                if not host or not port:
                    self._error(409, "未检测到可用的局域网 IP/端口；请确认宿主监听在局域网网卡上")
                    return
                try:
                    created = self.app.auth.create_pair_code(str(body.get("label", "")), int(body.get("ttl_seconds", 300) or 300))
                except (TypeError, ValueError) as exc:
                    self._error(400, str(exc))
                    return
                payload = build_pairing_payload(host, port, created["code"])
                self._json({
                    "ok": True,
                    "pairing": {
                        **created,
                        "host": host,
                        "port": port,
                        "payload": payload,
                        "qr_svg": qr_svg(payload),
                    },
                })
                return
            if path == "/api/invites":
                body = self._read_json()
                try:
                    invite = self.app.auth.create_invite(str(body.get("label", "")), int(body.get("days", 7) or 7))
                except ValueError as exc:
                    self._error(400, str(exc))
                    return
                self._json({"ok": True, "invite": invite})
                return
            if path.startswith("/api/invites/") and path.endswith("/revoke"):
                try:
                    invite_id = int(path[len("/api/invites/"):-len("/revoke")].strip("/"))
                except ValueError:
                    self._error(400, "邀请码 ID 无效")
                    return
                if self.app.auth.revoke_invite(invite_id):
                    self._json({"ok": True})
                else:
                    self._error(404, "邀请码不存在")
                return
            if path == "/api/session/start":
                ok, err = self.app.pipeline.start()
                self._json({"ok": ok, "error": err}, status=200 if ok else 400)
            elif path == "/api/session/stop":
                ok, err = self.app.pipeline.stop()
                self._json({"ok": ok, "error": err})
            elif path == "/api/config":
                patch = self._read_json()
                result = self.app.apply_config_patch(patch)
                self._json({"ok": True, "source_changed": result["source_changed"],
                            "needs_calibration": result["needs_calibration"], "config": result["config"]})
            elif path == "/api/seats":
                body = self._read_json()
                if self.app.pipeline.running:
                    self._error(409, "请先停止观察再标定座位")
                    return
                with self.app.lock:
                    merged = copy.deepcopy(self.app.cfg)
                    merged["seats"] = body.get("seats", [])
                    new = validate_config(merged)
                    save_config(new)
                    self.app.cfg = new
                    self.app.pipeline.set_config(new)
                self._json({"ok": True, "seats_count": len(new["seats"]), "seats": new["seats"]})
            elif path == "/api/calibration/auto":
                body = self._read_json()
                if self.app.pipeline.running:
                    self._error(409, "请先停止观察再标定座位")
                    return
                mode = str(body.get("mode") or "faces").lower()
                recognize = mode in ("recognize", "seats", "hybrid")
                try:
                    if recognize:
                        seats, meta = self.app.pipeline.recognize_seats()
                    else:
                        seats, meta = self.app.pipeline.auto_calibrate()
                except RuntimeError as exc:
                    self._error(400, str(exc))
                    return
                if not seats:
                    error = ("没有识别到座位候选。请调整摄像头角度/光线，确保能看到学生或椅子，或手动标定座位"
                             if recognize else
                             "没有检测到人脸。请让摄像头对准学生正面、改善光线/距离，或手动标定座位")
                    self._json({
                        "ok": False,
                        "error": error,
                        "face_count": meta.get("face_count", 0),
                        "person_count": meta.get("person_count", 0),
                        "chair_count": meta.get("chair_count", 0),
                        "empty_count": meta.get("empty_count", 0),
                        "note": meta.get("note", ""),
                        "preview_ts": meta.get("preview_ts"),
                        "mode": mode,
                    }, status=422)
                    return
                saved = False
                if bool(body.get("save", False)):
                    with self.app.lock:
                        merged = copy.deepcopy(self.app.cfg)
                        merged["seats"] = seats
                        new = validate_config(merged)
                        save_config(new)
                        self.app.cfg = new
                        self.app.pipeline.set_config(new)
                    seats = new["seats"]
                    saved = True
                self._json({
                    "ok": True,
                    "saved": saved,
                    "seats": seats,
                    "seats_count": len(seats),
                    "face_count": meta.get("face_count", 0),
                    "person_count": meta.get("person_count", 0),
                    "chair_count": meta.get("chair_count", 0),
                    "empty_count": meta.get("empty_count", 0),
                    "rows": meta.get("rows", 0),
                    "cols": meta.get("cols", 0),
                    "method": meta.get("method", ""),
                    "seat_model": bool(meta.get("seat_model", False)),
                    "mode": mode,
                    "note": meta.get("note", ""),
                    "preview_ts": meta.get("preview_ts"),
                })
            elif path == "/api/preview/refresh":
                data, err = self.app.pipeline.refresh_preview()
                self._json({"ok": data is not None, "error": err, "ts": self.app.pipeline.preview_ts},
                           status=200 if data is not None else 400)
            elif path == "/api/source/upload":
                self._handle_upload(query)
            elif path == "/api/alerts":
                body = self._read_json()
                cfg = self.app.set_alerts(bool(body.get("enabled", True)))
                self._json({"ok": True, "alerts_enabled": cfg["analysis"]["alerts_enabled"]})
            elif path == "/api/network/allow-firewall":
                ok, message = allow_firewall_elevated(self.app.port)
                self.app._fw_cache = (0.0, None)
                self._json({"ok": ok, "message": message}, status=200 if ok else 400)
            elif path == "/api/app/quit":
                self._json({"ok": True})
                def _shutdown():
                    time.sleep(0.35)
                    try:
                        self.server.shutdown()
                    except Exception:
                        pass
                threading.Thread(target=_shutdown, daemon=True).start()
            elif path == "/api/data/clear":
                self.app.pipeline.clear_data()
                self._json({"ok": True})
            elif path.startswith("/api/events/") and path.endswith("/review"):
                event_id = path[len("/api/events/"):-len("/review")].strip("/")
                body = self._read_json()
                try:
                    event = self.app.pipeline.review_event(event_id, body.get("action", ""), body.get("note", ""))
                except ValueError:
                    self._error(400, "action 必须是 confirm / false_positive / ignore")
                    return
                if event is None:
                    self._error(404, "事件不存在")
                else:
                    self._json({"ok": True, "event": event})
            else:
                self._error(404, "接口不存在")
        except RuntimeError as exc:
            self._error(409, str(exc))
        except ValueError as exc:
            self._error(400, str(exc))
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return
        except Exception as exc:
            log.exception("POST %s failed", path)
            self._error(500, f"服务器内部错误（{type(exc).__name__}）")

    def _handle_upload(self, query: dict) -> None:
        if self.app.pipeline.running:
            self._error(409, "请先停止观察再更换视频")
            return
        name = sanitize_filename((query.get("name") or ["video.mp4"])[0])
        ext = Path(name).suffix.lower()
        if ext not in (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"):
            self._error(400, "仅支持 MP4 / MOV / AVI / MKV / WEBM 视频")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._error(400, "缺少文件内容")
            return
        if length > 600 * 1024 * 1024:
            self._error(413, "视频超过 600MB，请压缩或截短后再上传")
            return
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        safe_stem = Path(name).stem[:40] or "video"
        target = UPLOAD_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{safe_stem}{ext}"
        remaining = length
        try:
            with target.open("wb") as out:
                while remaining > 0:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    out.write(chunk)
                    remaining -= len(chunk)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        if remaining > 0:
            target.unlink(missing_ok=True)
            self._error(400, "上传中断")
            return
        # Store a path relative to the app home (writable dir next to the exe /
        # project root) when possible; config.resolve_path checks both APP_HOME
        # and the bundled resource root.
        try:
            rel = str(target.resolve().relative_to(APP_HOME.resolve())).replace("\\", "/")
        except ValueError:
            rel = str(target.resolve())
        patch = {"source": {"type": "file", "path": rel, "loop": False, "speed": 1.0}, "seats": []}
        result = self.app.apply_config_patch(patch)
        self._json({"ok": True, "name": target.name, "path": rel, "config": result["config"],
                    "needs_calibration": True})


class ObserverHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second process bind the same port, so the
    # app could appear to start on a port that another program is already using.
    # Disable it there so automatic port fallback works reliably.
    allow_reuse_address = os.name != "nt"
    block_on_close = False

    def __init__(self, address, handler, app: AppState):
        self.app = app
        super().__init__(address, handler)


def create_server(host: str, port: int, app: AppState) -> ObserverHTTPServer:
    server = ObserverHTTPServer((host, port), Handler, app)
    app.host = host
    app.port = int(server.server_address[1])
    return server
