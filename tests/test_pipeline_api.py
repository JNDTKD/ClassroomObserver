from __future__ import annotations

import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

_DATA = Path(__file__).resolve().parent / "_data"
_DATA.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("CO_DATA_DIR", str(_DATA))

from app import config as app_config  # noqa: E402
from app.events import Observation  # noqa: E402
from app.pipeline import Pipeline  # noqa: E402
from app.server import AppState, create_server  # noqa: E402
from app.store import Store  # noqa: E402


class FakeVision:
    """Deterministic seat observations for API/pipeline tests (no models needed)."""

    def __init__(self):
        self.calls = 0

    def analyze_seat(self, frame, seat, ts):
        self.calls += 1
        sid = seat["id"]
        if sid in ("R2S1", "R2S2"):
            phase = int(ts * 4) % 2
            return Observation(
                seat_id=sid, ts=ts, present=True, face_visible=True,
                mouth_open=0.08 if phase == 0 else 0.42,
                turn=0.62 if sid == "R2S1" else -0.62,
                face_box=(seat["x1"] + 0.15, seat["y1"], seat["x2"] - 0.15, seat["y1"] + 0.25),
                head_box=(seat["x1"], seat["y1"], seat["x2"], seat["y1"] + 0.3),
                face_seen=True, pose_seen=True,
            )
        return Observation(
            seat_id=sid, ts=ts, present=True, face_visible=True, mouth_open=0.01, turn=0.0,
            face_box=(seat["x1"] + 0.15, seat["y1"], seat["x2"] - 0.15, seat["y1"] + 0.25),
            head_box=(seat["x1"], seat["y1"], seat["x2"], seat["y1"] + 0.3),
            face_seen=True, pose_seen=True,
        )

    def close(self):
        pass


class PipelineApiTests(unittest.TestCase):
    def setUp(self):
        self.cfg = app_config.validate_config({
            "source": {"type": "sample"},
            "seats": app_config.sample_seats(),
            "analysis": {"sensitivity": "high", "event_min_seconds": 2.2, "event_cooldown_seconds": 20.0},
        })
        app_config.save_config(self.cfg)
        self.store = Store()
        self.store.clear_all()
        self.pipeline = Pipeline(self.store, self.cfg)
        self.fake = FakeVision()
        self.pipeline.vision = self.fake  # bypass MediaPipe in this test
        self.app = AppState(self.store, self.pipeline, self.cfg)
        self.server = create_server("127.0.0.1", 0, self.app)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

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

    # ------------------------------------------------------------- helpers
    def call(self, path, method="GET", body=None, timeout=30):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, (json.loads(raw) if "json" in ctype else raw)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                return exc.code, json.loads(raw)
            except Exception:
                return exc.code, raw

    def wait_for_event(self, timeout=12.0):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            status, state = self.call("/api/state")
            if status == 200:
                last = state
                if state["events"]:
                    return state
            time.sleep(0.4)
        self.fail(f"no event within {timeout}s; last state keys: {list((last or {}).keys())}, stats={(last or {}).get('stats')}")

    # --------------------------------------------------------------- tests
    def test_homepage_and_static(self):
        # Without a browser session the root shows the login/setup page; the
        # app shell is only served after login (LAN tests cover that flow).
        status, body = self.call("/")
        self.assertEqual(status, 200)
        text = body.decode("utf-8") if isinstance(body, bytes) else str(body)
        self.assertIn("课堂观察助手", text)
        self.assertIn("设置管理员账号", text)
        self.assertNotIn("/static/app.js", text)
        status, login = self.call("/static/login.html")
        self.assertEqual(status, 200)
        self.assertIn("教师后台登录", login.decode("utf-8", "ignore"))
        status, appjs = self.call("/static/app.js")
        self.assertEqual(status, 200)
        self.assertIn("renderLan", appjs.decode("utf-8", "ignore"))

    def test_neon_core_easter_egg_assets_embedded(self):
        # neon-core is loaded as its own document (iframe) from the bundled
        # static directory; the runtime files must be present and untouched in
        # name/path contract.
        for path, needles in [
            ("/static/games/neon-core/index.html", [b'id="btn-start"', b"game.js", b"style.css"]),
            ("/static/games/neon-core/style.css", [b".hidden"]),
            ("/static/games/neon-core/game.js", [b"NeonCore", b"neoncore.best.v1"]),
        ]:
            status, body = self.call(path)
            self.assertEqual(status, 200, path)
            for needle in needles:
                self.assertIn(needle, body, path)
        status, host_html = self.call("/static/index.html")
        self.assertEqual(status, 200)
        for marker in (b'easterPromptModal', b'neonGameModal', b'neonGameFrame'):
            self.assertIn(marker, host_html)
        status, host_js = self.call("/static/app.js")
        self.assertEqual(status, 200)
        self.assertIn(b"/static/games/neon-core/index.html", host_js)
        self.assertIn(b"showEasterPrompt", host_js)

    def test_session_event_review_snapshot_and_csv(self):
        status, state = self.call("/api/state")
        self.assertEqual(status, 200)
        self.assertFalse(state["running"])
        self.assertEqual(state["seats_count"], 4)

        # preview for calibration
        status, res = self.call("/api/preview/refresh", "POST", {})
        self.assertEqual(status, 200, res)
        status, raw = self.call("/api/preview.jpg")
        self.assertEqual(status, 200)
        self.assertTrue(raw[:2] == b"\xff\xd8")

        status, res = self.call("/api/session/start", "POST", {})
        self.assertEqual(status, 200, res)
        state = self.wait_for_event()
        self.assertTrue(state["running"])
        self.assertGreaterEqual(state["pending_count"], 1)
        ev = state["events"][0]
        self.assertEqual(ev["title"], "疑似交头接耳")
        self.assertEqual(set(ev["seat_ids"]), {"R2S1", "R2S2"})
        self.assertTrue(ev["reasons"])
        self.assertIn("仅视觉", "".join(ev["reasons"]))
        event_id = ev["id"]

        # Confirm -> creates a blurred snapshot on disk and returns snapshot URL.
        status, res = self.call(f"/api/events/{event_id}/review", "POST", {"action": "confirm"})
        self.assertEqual(status, 200, res)
        confirmed = res["event"]
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertTrue(confirmed["snapshot_url"])
        status, snap = self.call(confirmed["snapshot_url"])
        self.assertEqual(status, 200)
        self.assertEqual(snap[:2], b"\xff\xd8")
        self.assertGreater(len(snap), 1000)

        # CSV export includes the confirmed event.
        status, csv_bytes = self.call("/api/events.csv")
        self.assertEqual(status, 200)
        csv_text = csv_bytes.decode("utf-8-sig")
        self.assertIn("疑似交头接耳", csv_text)
        self.assertIn("已确认关注", csv_text)

        status, res = self.call("/api/session/stop", "POST", {})
        self.assertEqual(status, 200, res)
        time.sleep(0.3)
        status, state = self.call("/api/state")
        self.assertFalse(state["running"])
        self.assertTrue(state["events"])

    def test_student_info_clean_live_and_v1_aliases(self):
        # info is public (like health) and advertises the versioned API.
        status, info = self.call("/api/info")
        self.assertEqual(status, 200)
        self.assertEqual(info["api_version"], "v1")
        self.assertEqual(info["app_version"], "0.1.9-rc1")
        self.assertEqual(info["web_version"], "Web 0.1.5 Alpha.1a")
        self.assertEqual(info["easter_egg_version"], "0.14 Alpha.1a-Beta6-rc1-25th Dec 2026")
        self.assertTrue(info["capabilities"]["student_status"])
        self.assertTrue(info["capabilities"]["clean_live"])

        # Preview/clean live before starting.
        self.call("/api/preview/refresh", "POST", {})
        status, raw = self.call("/api/live.jpg?clean=1")
        self.assertEqual(status, 200)
        self.assertEqual(raw[:2], b"\xff\xd8")

        # Student status exposes only monitoring data, never events/config/access codes.
        status, st = self.call("/api/student")
        self.assertEqual(status, 200)
        self.assertFalse(st["running"])
        for forbidden in ("events", "config", "network", "access_code", "pending_count", "seats"):
            self.assertNotIn(forbidden, st)
        self.assertIn("audio", st)
        self.assertIn("source", st)
        self.assertIn("model_ready", st)

        # Versioned aliases mirror the unversioned API.
        status, st1 = self.call("/api/v1/student")
        self.assertEqual(status, 200)
        self.assertEqual(st1["app_version"], st["app_version"])
        status, state1 = self.call("/api/v1/state")
        self.assertEqual(status, 200)
        self.assertIn("events", state1)
        status, events1 = self.call("/api/v1/events")
        self.assertEqual(status, 200)
        self.assertIn("events", events1)

        status, res = self.call("/api/session/start", "POST", {})
        self.assertEqual(status, 200, res)
        status, st = self.call("/api/student")
        self.assertEqual(status, 200)
        self.assertTrue(st["running"])
        self.assertNotIn("events", st)
        self.assertNotIn("pending_count", st)

        # Clean live frame appears once the worker has produced one.
        deadline = time.time() + 8.0
        got = None
        while time.time() < deadline:
            status, raw = self.call("/api/live.jpg?clean=1")
            if status == 200 and raw[:2] == b"\xff\xd8":
                got = raw
                break
            time.sleep(0.2)
        self.assertIsNotNone(got, "clean live frame not available")

        # Pause/stop via versioned POST aliases.
        status, res = self.call("/api/v1/alerts", "POST", {"enabled": False})
        self.assertEqual(status, 200)
        self.assertFalse(res["alerts_enabled"])
        status, res = self.call("/api/v1/session/stop", "POST", {})
        self.assertEqual(status, 200)
        time.sleep(0.2)
        status, st = self.call("/api/v1/student")
        self.assertFalse(st["running"])

    def test_alerts_pause_and_overlay(self):
        status, res = self.call("/api/session/start", "POST", {})
        self.assertEqual(status, 200, res)
        state = self.wait_for_event()
        status, overlay = self.call("/api/overlay")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(overlay["pending_count"], 1)
        self.assertIsNotNone(overlay["latest"])

        status, res = self.call("/api/alerts", "POST", {"enabled": False})
        self.assertEqual(status, 200)
        self.assertFalse(res["alerts_enabled"])
        time.sleep(0.3)
        status, overlay = self.call("/api/overlay")
        self.assertEqual(overlay["pending_count"], 0)
        self.assertFalse(overlay["alerts_enabled"])
        status, state = self.call("/api/state")
        self.assertFalse(state["alerts_enabled"])

        status, res = self.call("/api/alerts", "POST", {"enabled": True})
        self.assertTrue(res["alerts_enabled"])
        self.call("/api/session/stop", "POST", {})

    def test_review_false_positive_has_no_snapshot(self):
        self.call("/api/session/start", "POST", {})
        state = self.wait_for_event()
        ev = state["events"][0]
        status, res = self.call(f"/api/events/{ev['id']}/review", "POST", {"action": "false_positive"})
        self.assertEqual(status, 200, res)
        self.assertEqual(res["event"]["status"], "false_positive")
        self.assertIsNone(res["event"]["snapshot_url"])
        status, _ = self.call(f"/api/events/{ev['id']}/snapshot")
        self.assertEqual(status, 404)
        self.call("/api/session/stop", "POST", {})

    def test_config_patch_and_seats(self):
        status, res = self.call("/api/config", "POST", {
            "analysis": {"sensitivity": "low"},
            "privacy": {"save_snapshot_on_confirm": False},
        })
        self.assertEqual(status, 200, res)
        self.assertEqual(res["config"]["analysis"]["sensitivity"], "low")
        self.assertFalse(res["config"]["privacy"]["save_snapshot_on_confirm"])
        status, res = self.call("/api/config", "POST", {"source": {"type": "sample"}})
        self.assertEqual(status, 200, res)
        self.assertEqual(res["config"]["seats"][0]["id"], "R1S1")

        new_seats = [{"id": "A1", "label": "A1", "row": 1, "col": 1, "x1": 0.1, "y1": 0.2, "x2": 0.3, "y2": 0.5}]
        status, res = self.call("/api/seats", "POST", {"seats": new_seats})
        self.assertEqual(status, 200, res)
        self.assertEqual(res["seats_count"], 1)
        status, state = self.call("/api/state")
        self.assertEqual(state["seats_count"], 1)

    def test_auto_calibration_endpoint(self):
        seats = [
            {"id": "R1S1", "label": "1排1座", "row": 1, "col": 1, "x1": 0.10, "y1": 0.50, "x2": 0.28, "y2": 0.86},
            {"id": "R1S2", "label": "1排2座", "row": 1, "col": 2, "x1": 0.55, "y1": 0.50, "x2": 0.73, "y2": 0.86},
        ]
        meta = {"face_count": 2, "rows": 1, "cols": 2, "method": "fake", "note": "test", "preview_ts": 123.0}
        self.pipeline.auto_calibrate = lambda: (seats, meta)
        status, res = self.call("/api/calibration/auto", "POST", {})
        self.assertEqual(status, 200, res)
        self.assertTrue(res["ok"])
        self.assertFalse(res["saved"])
        self.assertEqual(res["seats_count"], 2)
        self.assertEqual(res["face_count"], 2)
        self.assertEqual(res["rows"], 1)
        self.assertEqual(res["cols"], 2)
        status, state = self.call("/api/state")
        self.assertEqual(state["seats_count"], 4)  # not saved yet

        status, res = self.call("/api/calibration/auto", "POST", {"save": True})
        self.assertEqual(status, 200, res)
        self.assertTrue(res["saved"])
        status, state = self.call("/api/state")
        self.assertEqual(state["seats_count"], 2)
        self.assertEqual(state["config"]["seats"][0]["id"], "R1S1")

        # No faces → explicit error; nothing is saved.
        self.pipeline.auto_calibrate = lambda: ([], {"face_count": 0, "rows": 0, "cols": 0, "note": "no faces", "preview_ts": 1.0})
        status, res = self.call("/api/calibration/auto", "POST", {})
        self.assertEqual(status, 422)
        self.assertFalse(res["ok"])
        self.assertIn("没有检测到人脸", res["error"])

        # Seat recognition mode: people/chairs can add candidates, including
        # empty-seat suggestions; it is separately reviewable before saving.
        self.pipeline.recognize_seats = lambda: (
            [{"id": "R1S1", "label": "1排1座", "row": 1, "col": 1,
              "x1": 0.1, "y1": 0.1, "x2": 0.2, "y2": 0.3}],
            {"face_count": 1, "person_count": 2, "chair_count": 2, "empty_count": 1,
             "rows": 1, "cols": 2, "method": "yunet+yolox", "seat_model": True,
             "note": "recognized", "preview_ts": 2.0},
        )
        status, res = self.call("/api/calibration/auto", "POST", {"mode": "recognize"})
        self.assertEqual(status, 200, res)
        self.assertEqual(res["mode"], "recognize")
        self.assertEqual(res["person_count"], 2)
        self.assertEqual(res["empty_count"], 1)
        self.assertTrue(res["seat_model"])
        self.assertEqual(len(res["seats"]), 1)

    def test_clear_data(self):
        self.call("/api/session/start", "POST", {})
        self.wait_for_event()
        self.call("/api/session/stop", "POST", {})
        status, res = self.call("/api/data/clear", "POST", {})
        self.assertEqual(status, 200)
        status, state = self.call("/api/state")
        self.assertEqual(state["events"], [])
        self.assertEqual(state["pending_count"], 0)


if __name__ == "__main__":
    unittest.main()
