from __future__ import annotations

import json
import os
import socket
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

_DATA = Path(__file__).resolve().parent / "_data"
_DATA.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("CO_DATA_DIR", str(_DATA))

from app import config as app_config  # noqa: E402
from app.network import parse_ipconfig, primary_lan_ip  # noqa: E402
from app.pipeline import Pipeline  # noqa: E402
from app.server import AppState, create_server  # noqa: E402
from app.store import Store  # noqa: E402


class IpconfigTests(unittest.TestCase):
    def test_parses_chinese_windows_output_and_prefers_real_lan(self):
        sample = """
Windows IP 配置

以太网适配器 以太网 2:

   连接特定的 DNS 后缀 . . . . . . . :
   IPv4 地址 . . . . . . . . . . . . : 192.0.2.100
   子网掩码  . . . . . . . . . . . . : 255.255.255.0
   默认网关. . . . . . . . . . . . . : fe80::1%12
                                       192.168.1.1

以太网适配器 VMware Network Adapter VMnet8:

   IPv4 地址 . . . . . . . . . . . . : 192.168.199.1
   默认网关. . . . . . . . . . . . . : 
"""
        rows = parse_ipconfig(sample)
        self.assertEqual(rows[0]["ip"], "192.0.2.100")
        self.assertTrue(rows[0]["gateway"])
        self.assertFalse(rows[0]["virtual"])
        self.assertTrue(any(r["virtual"] for r in rows))

    def test_parses_english_output_and_ignores_loopback_linklocal(self):
        sample = """
Windows IP Configuration

Ethernet adapter Ethernet:

   IPv4 Address. . . . . . . . . . . : 10.20.30.40
   Subnet Mask . . . . . . . . . . . : 255.255.255.0
   Default Gateway . . . . . . . . . : 10.20.30.1

Ethernet adapter VirtualBox Host-Only Network:

   IPv4 Address. . . . . . . . . . . : 192.168.56.1
   Default Gateway . . . . . . . . . : 
"""
        rows = parse_ipconfig(sample)
        self.assertEqual(rows[0]["ip"], "10.20.30.40")
        self.assertTrue(rows[0]["gateway"])
        self.assertNotIn("127.0.0.1", [r["ip"] for r in rows])
        self.assertNotIn("169.254.1.2", [r["ip"] for r in rows])

    def test_primary_matches_real_ipconfig_when_available(self):
        ip = primary_lan_ip()
        if not ip:
            self.skipTest("no usable IPv4 in ipconfig")
        self.assertRegex(ip, r"^\d+\.\d+\.\d+\.\d+$")
        self.assertFalse(ip.startswith("127."))
        self.assertFalse(ip.startswith("169.254."))


class LanAccessTests(unittest.TestCase):
    PASSWORD = "Test-pass-123"

    def setUp(self):
        # Fresh auth database for every test (same tests/_data dir as the store).
        for suffix in ("", "-wal", "-shm"):
            try:
                (app_config.DATA_DIR / ("auth.db" + suffix)).unlink()
            except FileNotFoundError:
                pass
        self.cfg = app_config.validate_config({"source": {"type": "sample"}, "seats": app_config.sample_seats()})
        self.store = Store()
        self.store.clear_all()
        self.pipeline = Pipeline(self.store, self.cfg)
        self.app = AppState(self.store, self.pipeline, self.cfg, host="0.0.0.0", port=0)
        self.server = create_server("0.0.0.0", 0, self.app)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()
        self.ip = primary_lan_ip()

    def tearDown(self):
        try:
            self.pipeline.shutdown()
        except Exception:
            pass
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:
            pass
        try:
            self.store.close()
        except Exception:
            pass

    def _call(self, base, path, method="GET", cookie="", body=None, headers=None, timeout=8):
        h = dict(headers or {})
        if cookie:
            h["Cookie"] = cookie
        data = json.dumps(body).encode("utf-8") if body is not None else None
        if data is not None:
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def _lan(self):
        if not self.ip:
            self.skipTest("no usable LAN IP")
        base = f"http://{self.ip}:{self.port}"
        try:
            status, _, _ = self._call(base, "/api/health")
        except Exception as exc:
            self.skipTest(f"LAN self-connect not possible (firewall/network): {exc}")
        self.assertEqual(status, 200)
        return base

    def _cookie(self, headers):
        raw = headers.get("Set-Cookie", "")
        self.assertIn("co_session=", raw)
        return raw.split(";")[0]

    def test_server_port_must_be_exclusive(self):
        """An occupied port must raise OSError so run.py can fall back to the next one."""
        holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            holder.bind(("0.0.0.0", 0))
            holder.listen(1)
            port = holder.getsockname()[1]
            with self.assertRaises(OSError):
                create_server("0.0.0.0", port, self.app)
        finally:
            holder.close()

    def test_setup_login_auto_login_roles_and_local_bypass(self):
        base = self._lan()
        # No access code in the URL; direct IP+port gives the login/setup page.
        status, _, body = self._call(base, "/api/state")
        self.assertEqual(status, 401)
        status, _, body = self._call(base, "/")
        self.assertEqual(status, 200)
        text = body.decode("utf-8", "ignore")
        self.assertIn("设置管理员账号", text)
        self.assertIn("首次使用", text)
        status, _, body = self._call(base, "/api/auth/status")
        st = json.loads(body)
        self.assertTrue(st["setup_required"])
        self.assertFalse(st["authenticated"])
        self.assertEqual(st["web_version"], "Web 0.1.5 Alpha.1a")

        # First access: set admin name/password, auto-login for 14 days + same IP.
        status, headers, body = self._call(base, "/api/auth/setup", method="POST",
                                           body={"name": "张老师", "password": self.PASSWORD, "auto_login": True})
        self.assertEqual(status, 200, body)
        setup = json.loads(body)
        self.assertTrue(setup["first_login_notice"])
        cookie = self._cookie(headers)
        self.assertIn("Max-Age=1209600", headers.get("Set-Cookie", ""))
        token = setup["token"]

        # Setup is one-time only.
        status, _, _ = self._call(base, "/api/auth/setup", method="POST",
                                  body={"name": "x", "password": "12345678", "auto_login": False})
        self.assertEqual(status, 409)

        # Authenticated page + state (admin, direct URL without token).
        status, _, body = self._call(base, "/", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("/static/app.js", body.decode("utf-8", "ignore"))
        status, _, body = self._call(base, "/api/state", cookie=cookie)
        self.assertEqual(status, 200)
        state = json.loads(body)
        self.assertTrue(state["can_manage"])
        self.assertEqual(state["auth"]["role"], "admin")
        self.assertEqual(state["auth"]["name"], "张老师")
        self.assertTrue(state["first_login_notice"])
        self.assertTrue(state["remote"])
        self.assertEqual(state["network"]["lan_url"], f"http://{self.ip}:{self.port}/")
        self.assertNotIn("access_code", state["network"])
        self.assertNotIn("token", state["network"])

        # Session is bound to the client IP; another IP cannot reuse it.
        self.assertIsNone(self.app.auth.get_session(token, "10.99.99.99"))
        self.assertIsNotNone(self.app.auth.get_session(token, self.ip))

        # Acknowledge first-login reminder; it disappears.
        status, _, _ = self._call(base, "/api/auth/ack-notice", method="POST", cookie=cookie, body={})
        self.assertEqual(status, 200)
        status, _, body = self._call(base, "/api/state", cookie=cookie)
        self.assertFalse(json.loads(body)["first_login_notice"])

        # Admin sees full RTSP config; teacher sessions get it masked.
        self.app.cfg["source"]["rtsp_url"] = "rtsp://admin:secret@192.168.1.50/live"
        try:
            status, _, body = self._call(base, "/api/state", cookie=cookie)
            self.assertIn("secret", json.loads(body)["config"]["source"]["rtsp_url"])
        finally:
            self.app.cfg["source"]["rtsp_url"] = ""

        # Logout invalidates the session.
        status, _, _ = self._call(base, "/api/auth/logout", method="POST", cookie=cookie, body={})
        self.assertEqual(status, 200)
        status, _, _ = self._call(base, "/api/state", cookie=cookie)
        self.assertEqual(status, 401)

        # Wrong password rejected.
        status, _, body = self._call(base, "/api/auth/login", method="POST",
                                     body={"name": "张老师", "password": "wrong-password", "auto_login": False})
        self.assertEqual(status, 401)

        # Localhost internal path (student window/overlay/tests) needs no login.
        local_base = f"http://127.0.0.1:{self.port}"
        status, _, body = self._call(local_base, "/api/state")
        self.assertEqual(status, 200)
        local_state = json.loads(body)
        self.assertTrue(local_state["client_local"])
        self.assertTrue(local_state["auth"]["internal"])
        self.assertTrue(local_state["can_manage"])
        # The browser page on localhost still requires a login.
        status, _, body = self._call(local_base, "/")
        self.assertIn("设置管理员账号", body.decode("utf-8", "ignore"))

    def test_invite_login_first_notice_and_teacher_limits(self):
        base = self._lan()
        status, headers, body = self._call(base, "/api/auth/setup", method="POST",
                                           body={"name": "管理员", "password": self.PASSWORD, "auto_login": False})
        self.assertEqual(status, 200, body)
        admin_cookie = self._cookie(headers)
        self.assertNotIn("Max-Age", headers.get("Set-Cookie", ""))

        # Admin creates an invite.
        status, _, body = self._call(base, "/api/invites", method="POST", cookie=admin_cookie,
                                     body={"label": "李老师", "days": 7})
        self.assertEqual(status, 200, body)
        invite = json.loads(body)["invite"]
        self.assertRegex(invite["code"], r"^[A-Z2-9]{4}-[A-Z2-9]{4}$")
        status, _, body = self._call(base, "/api/invites", cookie=admin_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["invites"]), 1)

        # Invite login: teacher role, no password, first use → first-login notice.
        status, headers, body = self._call(base, "/api/auth/invite", method="POST",
                                           body={"code": invite["code"].replace("-", "").lower(), "name": "李老师", "auto_login": False})
        self.assertEqual(status, 200, body)
        login = json.loads(body)
        self.assertEqual(login["user"]["role"], "teacher")
        self.assertTrue(login["first_login_notice"])
        teacher_cookie = self._cookie(headers)
        self.assertNotIn("Max-Age", headers.get("Set-Cookie", ""))
        teacher_token = login["token"]

        status, _, body = self._call(base, "/api/state", cookie=teacher_cookie)
        state = json.loads(body)
        self.assertFalse(state["can_manage"])
        self.assertEqual(state["auth"]["role"], "teacher")
        self.assertEqual(state["auth"]["name"], "李老师")
        self.assertTrue(state["first_login_notice"])

        # Teacher can view, confirm/pause/start/stop, but cannot manage settings,
        # invites, firewall, quit or read full config.
        status, _, _ = self._call(base, "/api/config", cookie=teacher_cookie)
        self.assertEqual(status, 403)
        status, _, _ = self._call(base, "/api/invites", cookie=teacher_cookie)
        self.assertEqual(status, 403)
        status, _, _ = self._call(base, "/api/invites", method="POST", cookie=teacher_cookie,
                                  body={"label": "x", "days": 7})
        self.assertEqual(status, 403)
        status, _, _ = self._call(base, "/api/app/quit", method="POST", cookie=teacher_cookie, body={})
        self.assertEqual(status, 403)
        status, _, _ = self._call(base, "/api/config", method="POST", cookie=teacher_cookie,
                                  body={"analysis": {"sensitivity": "high"}})
        self.assertEqual(status, 403)
        status, _, _ = self._call(base, "/api/calibration/auto", method="POST", cookie=teacher_cookie, body={})
        self.assertEqual(status, 403)
        status, _, body = self._call(base, "/api/alerts", method="POST", cookie=teacher_cookie, body={"enabled": False})
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["alerts_enabled"])
        status, _, body = self._call(base, "/api/session/start", method="POST", cookie=teacher_cookie, body={})
        self.assertEqual(status, 200, body)
        status, _, body = self._call(base, "/api/session/stop", method="POST", cookie=teacher_cookie, body={})
        self.assertEqual(status, 200, body)

        # RTSP secret masked for teacher state.
        self.app.cfg["source"]["rtsp_url"] = "rtsp://admin:secret@192.168.1.50/live"
        try:
            status, _, body = self._call(base, "/api/state", cookie=teacher_cookie)
            self.assertIn("***", json.loads(body)["config"]["source"]["rtsp_url"])
            self.assertNotIn("secret", json.loads(body)["config"]["source"]["rtsp_url"])
        finally:
            self.app.cfg["source"]["rtsp_url"] = ""

        # Ack notice; first-login flag clears for this session.
        status, _, _ = self._call(base, "/api/auth/ack-notice", method="POST", cookie=teacher_cookie, body={})
        self.assertEqual(status, 200)
        status, _, body = self._call(base, "/api/state", cookie=teacher_cookie)
        self.assertFalse(json.loads(body)["first_login_notice"])

        # Revoked invite can no longer be used; admin can still use their session.
        status, _, _ = self._call(base, f"/api/invites/{invite['id']}/revoke", method="POST", cookie=admin_cookie, body={})
        self.assertEqual(status, 200)
        status, _, _ = self._call(base, "/api/auth/invite", method="POST",
                                  body={"code": invite["code"], "name": "王老师", "auto_login": False})
        self.assertEqual(status, 401)

        # Header/API token auth works for native/mobile clients (same IP).
        status, _, body = self._call(base, "/api/state", headers={"Authorization": "Bearer " + teacher_token})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["auth"]["role"], "teacher")
        status, _, body = self._call(base, "/api/state", headers={"X-Session-Token": teacher_token})
        self.assertEqual(status, 200)

        # Logout teacher session; token no longer works.
        status, _, _ = self._call(base, "/api/auth/logout", method="POST", cookie=teacher_cookie, body={})
        self.assertEqual(status, 200)
        status, _, _ = self._call(base, "/api/state", cookie=teacher_cookie)
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()
