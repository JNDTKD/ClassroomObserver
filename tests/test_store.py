from __future__ import annotations

import os
import time
import unittest
import uuid
from pathlib import Path

_TMP = str(Path(__file__).resolve().parent / "_data")
Path(_TMP).mkdir(parents=True, exist_ok=True)
os.environ.setdefault("CO_DATA_DIR", _TMP)

from app.store import Store  # noqa: E402


def event(eid="evt_1", ts=None):
    ts = ts or time.time()
    return {
        "id": eid, "type": "talking_pair", "title": "疑似交头接耳",
        "seat_ids": ["R1S1", "R1S2"], "seat_labels": ["1排1座", "1排2座"],
        "start_ts": ts, "end_ts": ts + 3.2, "duration": 3.2, "confidence": 0.72,
        "reasons": ["两人转头相对", "一人嘴部持续运动"], "created_at": "2026-12-24T20:00:00+08:00",
    }


class StoreTests(unittest.TestCase):
    def setUp(self):
        db_path = os.path.join(_TMP, f"test_{self._testMethodName}_{uuid.uuid4().hex[:6]}.db")
        self.store = Store(db_path=db_path)
        sid = self.store.create_session("示例视频（演示）", [], {})
        self.sid = sid

    def tearDown(self):
        self.store.close()

    def test_add_review_confirm_and_csv(self):
        ev = self.store.add_event(self.sid, event())
        self.assertEqual(ev["status"], "pending")
        self.assertEqual(self.store.pending_count(self.sid), 1)
        path = self.store.evidence_path_for(self.sid, ev["id"])
        path.write_bytes(b"fake-jpg")
        reviewed = self.store.review_event(ev["id"], "confirm", snapshot_path=self.store.relative_evidence_path(path))
        self.assertEqual(reviewed["status"], "confirmed")
        self.assertTrue(reviewed["snapshot_url"])
        self.assertIsNotNone(self.store.resolve_snapshot(ev["id"]))
        csv_text = self.store.csv_text(self.sid)
        self.assertIn("疑似交头接耳", csv_text)
        self.assertIn("已确认关注", csv_text)
        self.assertTrue(csv_text.startswith("\ufeff"))

    def test_false_positive_discards_snapshot(self):
        ev = self.store.add_event(self.sid, event("evt_2"))
        path = self.store.evidence_path_for(self.sid, ev["id"])
        path.write_bytes(b"fake-jpg")
        reviewed = self.store.review_event(ev["id"], "false_positive", snapshot_path=self.store.relative_evidence_path(path))
        self.assertEqual(reviewed["status"], "false_positive")
        self.assertFalse(path.exists())
        self.assertIsNone(reviewed["snapshot_url"])

    def test_invalid_action_raises(self):
        ev = self.store.add_event(self.sid, event("evt_3"))
        with self.assertRaises(ValueError):
            self.store.review_event(ev["id"], "maybe")

    def test_cleanup_removes_old_events_and_snapshots(self):
        old = event("evt_old", ts=time.time() - 10 * 86400)
        ev = self.store.add_event(self.sid, old)
        path = self.store.evidence_path_for(self.sid, ev["id"])
        path.write_bytes(b"old")
        self.store.review_event(ev["id"], "confirm", snapshot_path=self.store.relative_evidence_path(path))
        removed = self.store.cleanup(7)
        self.assertEqual(removed, 1)
        self.assertIsNone(self.store.get_event(ev["id"]))
        self.assertFalse(path.exists())

    def test_clear_all(self):
        ev = self.store.add_event(self.sid, event("evt_4"))
        path = self.store.evidence_path_for(self.sid, ev["id"])
        path.write_bytes(b"x")
        self.store.clear_all()
        self.assertEqual(self.store.count_events(), 0)
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
