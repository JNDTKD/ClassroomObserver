from __future__ import annotations

import os
import unittest
from pathlib import Path

_DATA = Path(__file__).resolve().parent / "_data"
_DATA.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("CO_DATA_DIR", str(_DATA))

from app import config  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_sample_seats_are_valid(self):
        seats = config.sample_seats()
        self.assertEqual(len(seats), 4)
        for seat in seats:
            self.assertGreater(seat["x2"], seat["x1"])
            self.assertGreater(seat["y2"], seat["y1"])
            self.assertTrue(seat["label"].endswith("座"))

    def test_invalid_seats_are_dropped_or_clamped(self):
        raw = [
            {"id": "bad", "x1": 0.9, "y1": 0.9, "x2": 0.1, "y2": 0.1},   # normalized by sorting x/y
            {"id": "tiny", "x1": 0.1, "y1": 0.1, "x2": 0.11, "y2": 0.11},  # too small -> dropped
            {"id": "ok", "row": 2, "col": 3, "x1": 0.2, "y1": 0.3, "x2": 0.4, "y2": 0.6},
        ]
        cfg = config.validate_config({"seats": raw})
        ids = [s["id"] for s in cfg["seats"]]
        self.assertIn("bad", ids)
        self.assertIn("ok", ids)
        self.assertNotIn("tiny", ids)
        bad = next(s for s in cfg["seats"] if s["id"] == "bad")
        self.assertLess(bad["x1"], bad["x2"])
        self.assertLess(bad["y1"], bad["y2"])

    def test_sensitivity_applies_thresholds(self):
        low = config.validate_config({"analysis": {"sensitivity": "low"}})["analysis"]
        high = config.validate_config({"analysis": {"sensitivity": "high"}})["analysis"]
        self.assertGreater(low["event_min_seconds"], high["event_min_seconds"])
        self.assertGreater(low["head_turn_threshold"], high["head_turn_threshold"])
        self.assertGreater(low["mouth_active_range"], high["mouth_active_range"])

    def test_invalid_source_type_falls_back_to_sample(self):
        cfg = config.validate_config({"source": {"type": "magic"}})
        self.assertEqual(cfg["source"]["type"], "sample")

    def test_real_classroom_sample_type_is_allowed(self):
        cfg = config.validate_config({"source": {"type": "sample_real"}})
        self.assertEqual(cfg["source"]["type"], "sample_real")
        self.assertTrue(str(config.source_uri(cfg)).endswith("classroom_real.mp4"))

    def test_mask_url_hides_password(self):
        masked = config.mask_url("rtsp://admin:secret@192.168.1.64:554/Streaming/Channels/101")
        self.assertNotIn("secret", masked)
        self.assertIn("192.168.1.64", masked)


if __name__ == "__main__":
    unittest.main()
