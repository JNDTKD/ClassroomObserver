from __future__ import annotations

import unittest

from app.events import Observation, TalkingEventEngine


def seats():
    return [
        {"id": "R1S1", "label": "1排1座", "row": 1, "col": 1, "x1": 0.10, "y1": 0.40, "x2": 0.26, "y2": 0.80},
        {"id": "R1S2", "label": "1排2座", "row": 1, "col": 2, "x1": 0.32, "y1": 0.40, "x2": 0.48, "y2": 0.80},
        {"id": "R2S1", "label": "2排1座", "row": 2, "col": 1, "x1": 0.10, "y1": 0.25, "x2": 0.26, "y2": 0.55},
    ]


def analysis(**over):
    base = {
        "event_min_seconds": 2.0, "event_cooldown_seconds": 8.0, "quiet_grace_seconds": 1.0,
        "mouth_active_range": 0.14, "head_turn_threshold": 0.22, "pair_center_max_distance": 0.30,
        "evidence_hold_seconds": 180.0,
    }
    base.update(over)
    return base


def obs(seat_id, ts, turn=None, mouth=None, face=True, present=True, motion=None):
    return Observation(seat_id=seat_id, ts=ts, present=present, face_visible=face and mouth is not None,
                       mouth_open=mouth, turn=turn, face_seen=face, pose_seen=True, motion=motion)


class EventEngineTests(unittest.TestCase):
    def test_pair_event_with_audio(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        updates = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.55, mouth=0.10 if i % 2 == 0 else 0.40),
                obs("R1S2", t, turn=-0.55, mouth=0.38 if i % 2 == 0 else 0.08),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=True)
            new += res.new_events
            updates += res.updates
        self.assertEqual(len(new), 1, new)
        ev = new[0]
        self.assertEqual(ev["type"], "talking_pair")
        self.assertEqual(ev["seat_ids"], ["R1S1", "R1S2"])
        self.assertIn("检测到语音活动", ev["reasons"])
        self.assertGreaterEqual(ev["confidence"], 0.55)
        self.assertLessEqual(ev["duration"], 2.6)
        self.assertGreaterEqual(ev["duration"], 1.9)

    def test_visual_only_pair_is_capped_and_flagged(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(7):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.6, mouth=0.05 if i % 2 == 0 else 0.40),
                obs("R1S2", t, turn=-0.6, mouth=0.42 if i % 2 == 0 else 0.06),
            ]
            res = engine.update(observations, now=t, audio_available=False, audio_recent=False)
            new += res.new_events
        self.assertEqual(len(new), 1)
        self.assertLessEqual(new[0]["confidence"], 0.70)
        self.assertTrue(any("仅视觉" in r for r in new[0]["reasons"]))

    def test_no_event_when_audio_only(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.0, mouth=0.10),
                obs("R1S2", t, turn=0.0, mouth=0.10),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=True)
            new += res.new_events
        self.assertEqual(new, [])

    def test_no_event_when_mouth_constant(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.6, mouth=0.20),
                obs("R1S2", t, turn=-0.6, mouth=0.20),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=True)
            new += res.new_events
        self.assertEqual(new, [])

    def test_single_visual_event_requires_turned_away_head(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(7):
            t = i * 0.5
            observations = [obs("R2S1", t, turn=0.5, mouth=0.08 if i % 2 == 0 else 0.38)]
            res = engine.update(observations, now=t, audio_available=False, audio_recent=False)
            new += res.new_events
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["type"], "talking_single")
        self.assertEqual(new[0]["seat_ids"], ["R2S1"])
        self.assertLessEqual(new[0]["confidence"], 0.68)

    def test_single_visual_front_facing_does_not_fire(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(7):
            t = i * 0.5
            observations = [obs("R2S1", t, turn=0.05, mouth=0.08 if i % 2 == 0 else 0.38)]
            res = engine.update(observations, now=t, audio_available=False, audio_recent=False)
            new += res.new_events
        self.assertEqual(new, [])

    def test_audio_pair_without_face_mouth_does_not_fire(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.6, mouth=None, face=False),
                obs("R1S2", t, turn=-0.6, mouth=None, face=False),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=True)
            new += res.new_events
        self.assertEqual(new, [])

    def test_single_audio_front_facing_does_not_fire(self):
        """A forward-facing student with audio+mouth could be answering; do not flag."""
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [obs("R2S1", t, turn=0.05, mouth=0.05 if i % 2 == 0 else 0.40)]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=True)
            new += res.new_events
        self.assertEqual(new, [])

    def test_pair_can_have_one_clear_turn_and_one_listener(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.55, mouth=0.02),
                obs("R1S2", t, turn=-0.12, mouth=0.05 if i % 2 == 0 else 0.40),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=True)
            new += res.new_events
        self.assertEqual(len(new), 1, new)
        self.assertEqual(new[0]["type"], "talking_pair")

    def test_cooldown_and_episode_restart(self):
        engine = TalkingEventEngine(seats(), analysis(event_min_seconds=1.0, event_cooldown_seconds=5.0))
        new = []
        # Episode 1: 0-1.5s
        for i in range(4):
            t = i * 0.5
            res = engine.update([
                obs("R1S1", t, turn=0.6, mouth=0.05 if i % 2 == 0 else 0.40),
                obs("R1S2", t, turn=-0.6, mouth=0.42 if i % 2 == 0 else 0.06),
            ], now=t, audio_available=True, audio_recent=True)
            new += res.new_events
        self.assertEqual(len(new), 1)
        # Quiet for several seconds: stale evidence expires, grace expires, and
        # the episode is closed before a new one starts.
        for t in (2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.0):
            engine.update([], now=t, audio_available=True, audio_recent=False)
        # Restart at 7.0s, after cooldown (emit at 1.5 + 5s = 6.5s).
        for t in (7.0, 7.5, 8.0, 8.5):
            res = engine.update([
                obs("R1S1", t, turn=0.6, mouth=0.05 if int(t * 2) % 2 == 0 else 0.40),
                obs("R1S2", t, turn=-0.6, mouth=0.42 if int(t * 2) % 2 == 0 else 0.06),
            ], now=t, audio_available=True, audio_recent=True)
            new += res.new_events
        self.assertGreaterEqual(len(new), 2, new)

    def test_ambient_audio_pair_uses_visual_evidence_with_motion(self):
        """Audio track exists but VAD found no speech: allow one-mouth visual pair."""
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.6, mouth=0.05 if i % 2 == 0 else 0.40, motion=8.0),
                obs("R1S2", t, turn=-0.6, mouth=0.42 if i % 2 == 0 else 0.06, motion=7.0),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=False)
            new += res.new_events
        self.assertEqual(len(new), 1, new)
        self.assertTrue(any("仅视觉" in r for r in new[0]["reasons"]))

    def test_ambient_audio_pair_without_motion_stays_conservative(self):
        engine = TalkingEventEngine(seats(), analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R1S1", t, turn=0.6, mouth=0.05 if i % 2 == 0 else 0.40, motion=1.0),
                obs("R1S2", t, turn=-0.6, mouth=0.42 if i % 2 == 0 else 0.06, motion=1.2),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=False)
            new += res.new_events
        self.assertEqual(new, [])

    def test_back_row_adjacent_strong_mouths_do_not_require_head_turn(self):
        close_seats = [
            {"id": "R5S11", "label": "5排11座", "row": 5, "col": 11, "x1": 0.78, "y1": 0.14, "x2": 0.84, "y2": 0.28},
            {"id": "R5S12", "label": "5排12座", "row": 5, "col": 12, "x1": 0.84, "y1": 0.14, "x2": 0.90, "y2": 0.28},
        ]
        engine = TalkingEventEngine(close_seats, analysis())
        new = []
        for i in range(8):
            t = i * 0.5
            observations = [
                obs("R5S11", t, turn=0.0, mouth=0.20 if i % 2 == 0 else 0.65, motion=1.5),
                obs("R5S12", t, turn=0.0, mouth=0.15 if i % 2 == 0 else 0.55, motion=1.2),
            ]
            res = engine.update(observations, now=t, audio_available=True, audio_recent=False)
            new += res.new_events
        self.assertEqual(len(new), 1, new)
        self.assertEqual(new[0]["type"], "talking_pair")
        self.assertTrue(any("相邻低语" in r for r in new[0]["reasons"]))

    def test_sample_seat_pair_build(self):
        from app.config import sample_seats
        engine = TalkingEventEngine(sample_seats(), analysis())
        keys = [p.key for p in engine.pairs]
        self.assertIn("pair:R2S1|R2S2", keys)
        self.assertNotIn("pair:R1S1|R1S2", keys)


if __name__ == "__main__":
    unittest.main()
