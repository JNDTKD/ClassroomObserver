from __future__ import annotations

import math
import statistics
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Iterable

from .util import clamp, fmt_clock, iso_now


@dataclass
class Observation:
    seat_id: str
    ts: float
    present: bool = False
    face_visible: bool = False
    mouth_open: float | None = None
    turn: float | None = None          # + = toward image right, - = toward image left
    head_box: tuple[float, float, float, float] | None = None
    face_box: tuple[float, float, float, float] | None = None
    pose_seen: bool = False
    face_seen: bool = False
    motion: float | None = None       # normalized seat-region motion (0.25s scale)


@dataclass
class PairInfo:
    key: str
    left: str
    right: str
    distance: float


@dataclass
class CandidateState:
    active: bool = False
    since: float | None = None
    last_true: float | None = None
    quiet_since: float | None = None
    emitted: bool = False
    event_id: str | None = None
    cooldown_until: float = 0.0
    reasons: set[str] = field(default_factory=set)
    peak: float = 0.0
    last_update: float = 0.0


@dataclass
class EngineResult:
    new_events: list[dict] = field(default_factory=list)
    updates: list[dict] = field(default_factory=list)
    active_seats: list[str] = field(default_factory=list)
    active_pairs: list[dict] = field(default_factory=list)


EVENT_TITLES = {
    "talking_pair": "疑似交头接耳",
    "talking_single": "疑似持续讲话",
}


class TalkingEventEngine:
    """Turns per-seat visual/audio observations into reviewable events.

    The engine never identifies a student. It only knows seat IDs, and every
    event is a *candidate* for a teacher to confirm or dismiss.

    Visual-only mode is deliberately conservative: a pair needs both heads
    turned toward each other plus mouth movement; a single seat needs mouth
    movement plus a head turned away from the front. Audio presence is used as
    supporting evidence when the camera exposes an audio stream, but never as
    the only signal (a teacher's voice alone must not trigger an alert).
    """

    def __init__(self, seats: list[dict], analysis: dict):
        self.seats = list(seats)
        self.by_id = {s["id"]: s for s in self.seats}
        self.analysis = dict(analysis)
        self.min_seconds = float(analysis.get("event_min_seconds", 3.0))
        self.cooldown = float(analysis.get("event_cooldown_seconds", 20.0))
        self.mouth_range = float(analysis.get("mouth_active_range", 0.14))
        self.turn_threshold = float(analysis.get("head_turn_threshold", 0.22))
        self.pair_max_dist = float(analysis.get("pair_center_max_distance", 0.30))
        self.grace = float(analysis.get("quiet_grace_seconds", 1.6))
        self.history_seconds = 8.0
        # A seat is sampled more slowly in a large class; evidence older than this
        # must not keep an episode alive forever. Keep the window wide enough to
        # contain two samples for the slowest large-class round-robin.
        self.stale_seconds = max(3.0, min(6.0, len(self.seats) / 6.0))
        # Speech has natural pauses. Once mouth movement has been observed, keep
        # that cue alive for a short memory so sparse sampling does not require a
        # contiguous run of "mouth open" samples.
        self.mouth_memory = max(4.0, self.stale_seconds)
        self._mouth_active_at: dict[str, float] = {}
        self.history: dict[str, deque[Observation]] = {s["id"]: deque(maxlen=40) for s in self.seats}
        self.pairs = self._build_pairs()
        self.states: dict[str, CandidateState] = {}

    # ---------------------------------------------------------------- setup
    def _build_pairs(self) -> list[PairInfo]:
        """Same-row, next-column neighbours that are close enough on screen."""
        by_row: dict[int, list[dict]] = {}
        for seat in self.seats:
            by_row.setdefault(int(seat.get("row", 0)), []).append(seat)
        pairs: list[PairInfo] = []
        for row_seats in by_row.values():
            row_seats.sort(key=lambda s: (int(s.get("col", 0)), (s["x1"] + s["x2"]) / 2))
            for left, right in zip(row_seats, row_seats[1:]):
                if int(right.get("col", 0)) - int(left.get("col", 0)) != 1:
                    continue
                lcx, lcy = (left["x1"] + left["x2"]) / 2, (left["y1"] + left["y2"]) / 2
                rcx, rcy = (right["x1"] + right["x2"]) / 2, (right["y1"] + right["y2"]) / 2
                dist = math.hypot(rcx - lcx, rcy - lcy)
                if dist > self.pair_max_dist:
                    continue
                if rcx < lcx:
                    left, right = right, left
                pairs.append(PairInfo(f"pair:{left['id']}|{right['id']}", left["id"], right["id"], round(dist, 3)))
        return pairs

    def rebuild(self, seats: list[dict]) -> None:
        self.seats = list(seats)
        self.by_id = {s["id"]: s for s in self.seats}
        self.history = {s["id"]: deque(maxlen=40) for s in self.seats}
        self.pairs = self._build_pairs()
        self.states = {}
        self._mouth_active_at = {}

    # -------------------------------------------------------------- helpers
    def _push(self, obs: Observation) -> None:
        if obs.seat_id not in self.history:
            return
        buf = self.history[obs.seat_id]
        # The pipeline passes the latest observation for every seat each tick;
        # the same timestamp must not be appended repeatedly or stale evidence
        # would look permanently fresh.
        if buf and obs.ts <= buf[-1].ts:
            return
        buf.append(obs)
        cutoff = obs.ts - self.history_seconds
        while buf and buf[0].ts < cutoff:
            buf.popleft()

    def _recent(self, seat_id: str, now: float, window: float) -> list[Observation]:
        buf = self.history.get(seat_id) or []
        return [o for o in buf if now - o.ts <= window]

    def _mouth_metric(self, seat_id: str, now: float) -> tuple[bool, float, int]:
        # Use only the current episode window, not ancient samples from before a
        # quiet gap; otherwise an old mouth value can combine with a new one and
        # create a false range.
        obs = [o for o in self._recent(seat_id, now, self.stale_seconds + 0.5)
               if o.face_visible and o.mouth_open is not None]
        if not obs:
            return False, 0.0, 0
        # Do not let a stale mouth sample keep a seat "talking" forever.
        if now - obs[-1].ts > self.stale_seconds:
            return False, 0.0, len(obs)
        vals = [float(o.mouth_open) for o in obs]
        if len(vals) < 2:
            return False, 0.0, len(vals)
        value_range = max(vals) - min(vals)
        if value_range >= self.mouth_range:
            self._mouth_active_at[seat_id] = now
            return True, round(value_range, 3), len(vals)
        last_active = self._mouth_active_at.get(seat_id)
        if last_active is not None and now - last_active <= self.mouth_memory:
            return True, round(value_range, 3), len(vals)
        return False, round(value_range, 3), len(vals)

    def _turn(self, seat_id: str, now: float) -> tuple[float | None, list[float]]:
        turns = [o.turn for o in self._recent(seat_id, now, self.stale_seconds) if o.turn is not None]
        if not turns:
            return None, []
        recent = turns[-3:]
        return float(statistics.median(recent)), [round(float(x), 2) for x in recent]

    def _motion(self, seat_id: str, now: float) -> float | None:
        vals = [o.motion for o in self._recent(seat_id, now, self.stale_seconds)
                if getattr(o, "motion", None) is not None]
        if not vals:
            return None
        return float(statistics.median(vals[-3:]))

    def _motion_threshold(self, pair: PairInfo, now: float) -> float:
        """Scale the motion gate with the seat sampling interval.

        With dense classes a seat may only be sampled every ~2 s; the same
        normalised motion is smaller than at 0.5 s sampling. In real pipeline
        runs at ~2 s spacing a value of ~1 is already meaningful; a faster
        0.5 s observation stream needs ~4 to separate moving talkers from
        static/blurred back-row boxes.
        """
        gaps: list[float] = []
        for sid in (pair.left, pair.right):
            ts = [o.ts for o in self._recent(sid, now, self.stale_seconds)]
            gaps.extend(b - a for a, b in zip(ts, ts[1:]) if b > a)
        if not gaps:
            return 4.0
        gap = max(0.4, min(3.0, float(statistics.median(gaps))))
        return max(1.0, min(4.0, 4.0 * 0.5 / gap))

    def _recent_seen(self, seat_id: str, now: float, window: float | None = None) -> bool:
        return any(o.present for o in self._recent(seat_id, now, window or self.stale_seconds))

    def _recent_face(self, seat_id: str, now: float, window: float | None = None) -> bool:
        return any(o.face_visible for o in self._recent(seat_id, now, window or self.stale_seconds))

    def _label(self, seat_id: str) -> str:
        return self.by_id.get(seat_id, {}).get("label", seat_id)

    # ------------------------------------------------------------- evaluate
    def _pair_evidence(self, pair: PairInfo, now: float, audio_available: bool,
                       audio_recent: bool) -> tuple[bool, float, set[str], str | None]:
        if not (self._recent_seen(pair.left, now) and self._recent_seen(pair.right, now)):
            return False, 0.0, set(), None
        pair_txt = f"{self._label(pair.left)} ↔ {self._label(pair.right)}"
        m_left, r_left, _ = self._mouth_metric(pair.left, now)
        m_right, r_right, _ = self._mouth_metric(pair.right, now)
        mouth_any = m_left or m_right
        mouth_both = m_left and m_right
        motion_l = self._motion(pair.left, now)
        motion_r = self._motion(pair.right, now)
        motion_vals = [v for v in (motion_l, motion_r) if v is not None]
        motion_ok = bool(motion_vals and max(motion_vals) >= self._motion_threshold(pair, now))

        # Back-row whispers: in blurred/last-row seats the pose estimate is
        # unreliable (the head can look forward while the student whispers).
        # When BOTH students clearly move their mouths and they are physically
        # adjacent, accept the pair without a head-turn requirement. Only when
        # an audio track exists but its VAD found no speech; this keeps the old
        # conservative rules when there is no audio track at all.
        strong_both = (mouth_both and r_left >= 0.35 and r_right >= 0.35
                       and pair.distance <= 0.18)
        if audio_available and not audio_recent and strong_both:
            return True, 0.60, {"两人嘴部持续运动", "两人相邻低语", "仅视觉判断，可靠度有限"}, pair_txt

        ta, _ = self._turn(pair.left, now)
        tb, _ = self._turn(pair.right, now)
        if ta is None or tb is None:
            return False, 0.0, set(), None
        # Both should be oriented toward each other; one side may be subtler
        # (e.g. a listener angled toward the speaker), but at least one must
        # clearly turn past the threshold.
        toward_right = ta >= self.turn_threshold * 0.35
        toward_left = tb <= -self.turn_threshold * 0.35
        strong_turn = ta >= self.turn_threshold or tb <= -self.turn_threshold
        if not (toward_right and toward_left and strong_turn):
            return False, 0.0, set(), None
        # A head turn alone is not enough: at least one student must show mouth
        # movement. This keeps a teacher's voice or a pair turning to look at a
        # noise from becoming an alert.
        if not mouth_any:
            return False, 0.0, set(), None
        if audio_available and not audio_recent:
            # Ambient/low-level audio (no speech detected) behaves like
            # visual-only evidence, but require actual seat motion so a static
            # blurred/overlapped crop cannot produce a false alert. Older/fake
            # observation streams without motion keep the previous stricter
            # "both mouths" rule.
            if motion_vals:
                if not motion_ok:
                    return False, 0.0, set(), None
            elif not mouth_both:
                return False, 0.0, set(), None
        reasons = {"两人转头相对"}
        if mouth_both:
            reasons.add("两人嘴部持续运动")
        elif mouth_any:
            reasons.add("一人嘴部持续运动")
        if audio_available and audio_recent:
            reasons.add("检测到语音活动")
        else:
            reasons.add("仅视觉判断，可靠度有限")
        score = 0.55
        if audio_available and audio_recent:
            score += 0.13
        if mouth_both:
            score += 0.10
        elif mouth_any:
            score += 0.04
        if not audio_available:
            score = min(score, 0.70)
        score = clamp(score, 0.35, 0.93)
        return True, score, reasons, pair_txt

    def _single_evidence(self, seat_id: str, now: float, audio_available: bool,
                         audio_recent: bool) -> tuple[bool, float, set[str]]:
        if not self._recent_seen(seat_id, now) or not self._recent_face(seat_id, now):
            return False, 0.0, set()
        mouth, rng, _ = self._mouth_metric(seat_id, now)
        if not mouth:
            return False, 0.0, set()
        turn, _ = self._turn(seat_id, now)
        turned_away = turn is not None and abs(turn) >= self.turn_threshold * 0.8
        # A single seat is only a "secretly talking" candidate when the head is
        # turned away from the front; a forward-facing answer/reading is not a
        # discipline concern and would otherwise fire whenever the teacher talks.
        if not turned_away:
            return False, 0.0, set()
        reasons = {"嘴部持续运动", "头部偏离前方"}
        if audio_available:
            if not audio_recent:
                return False, 0.0, set()
            reasons.add("检测到语音活动")
        else:
            reasons.add("仅视觉判断，可靠度有限")
        score = 0.52
        if audio_available and audio_recent:
            score += 0.15
        if rng >= self.mouth_range * 1.6:
            score += 0.08
        if not audio_available:
            score = min(score, 0.68)
        return True, clamp(score, 0.32, 0.88), reasons

    # ----------------------------------------------------------------- main
    def update(self, observations: Iterable[Observation], now: float,
               audio_available: bool, audio_recent: bool) -> EngineResult:
        for obs in observations:
            self._push(obs)
        result = EngineResult()

        pair_true: dict[str, tuple[bool, float, set[str], str | None]] = {}
        pair_active_seats: set[str] = set()
        for pair in self.pairs:
            ev = self._pair_evidence(pair, now, audio_available, audio_recent)
            pair_true[pair.key] = ev
            state = self.states.setdefault(pair.key, CandidateState())
            if ev[0] or (state.active and state.last_true is not None and now - state.last_true <= self.grace):
                pair_active_seats.update((pair.left, pair.right))

        # Pairs first, so an active pair suppresses duplicate single-seat events.
        for pair in self.pairs:
            ok, score, reasons, pair_txt = pair_true[pair.key]
            state = self.states[pair.key]
            if ok:
                self._on_true(state, now, score, reasons)
                state.peak = max(state.peak, score)
                if state.peak >= 0.0 and state.event_id and state.emitted:
                    pair_active_seats.update((pair.left, pair.right))
                    if state.event_id not in result.active_pairs:
                        result.active_pairs.append({"id": state.event_id, "seats": [pair.left, pair.right],
                                                    "labels": [self._label(pair.left), self._label(pair.right)]})
                if state.emitted and state.event_id and (now - state.last_update >= 1.0):
                    state.last_update = now
                    result.updates.append({"id": state.event_id, "end_ts": now,
                                           "duration": round(now - (state.since or now), 2),
                                           "confidence": round(state.peak, 2)})
                if not state.emitted and now - (state.since or now) >= self.min_seconds and now >= state.cooldown_until:
                    ev = self._emit("talking_pair", [pair.left, pair.right], state, now, score, reasons)
                    result.new_events.append(ev)
                    state.peak = score
                    if pair_txt:
                        state.reasons.add(pair_txt)
            else:
                ev = self._on_false(state, now, "talking_pair", [pair.left, pair.right], score, reasons)
                if ev:
                    result.updates.append(ev)

        for seat in self.seats:
            sid = seat["id"]
            state = self.states.setdefault(f"single:{sid}", CandidateState())
            if sid in pair_active_seats:
                ev = self._on_false(state, now, "talking_single", [sid], 0.0, set())
                if ev:
                    result.updates.append(ev)
                continue
            ok, score, reasons = self._single_evidence(sid, now, audio_available, audio_recent)
            if ok:
                self._on_true(state, now, score, reasons)
                state.peak = max(state.peak, score)
                if state.emitted and state.event_id and (now - state.last_update >= 1.0):
                    state.last_update = now
                    result.updates.append({"id": state.event_id, "end_ts": now,
                                           "duration": round(now - (state.since or now), 2),
                                           "confidence": round(state.peak, 2)})
                if not state.emitted and now - (state.since or now) >= self.min_seconds and now >= state.cooldown_until:
                    ev = self._emit("talking_single", [sid], state, now, score, reasons)
                    result.new_events.append(ev)
                    state.peak = score
            else:
                ev = self._on_false(state, now, "talking_single", [sid], score, reasons)
                if ev:
                    result.updates.append(ev)

        active: set[str] = set()
        for sid in self.by_id:
            state = self.states.get(f"single:{sid}")
            if state is not None and state.active and state.last_true is not None and now - state.last_true <= self.grace:
                active.add(sid)
        active.update(pair_active_seats)
        result.active_seats = sorted(active)
        return result

    # -------------------------------------------------------------- state
    def _on_true(self, state: CandidateState, now: float, score: float, reasons: set[str]) -> None:
        if not state.active:
            state.active = True
            state.since = now
            state.emitted = False
            state.event_id = None
            state.peak = 0.0
            state.reasons = set()
            state.quiet_since = None
        state.last_true = now
        state.quiet_since = None
        state.reasons.update(reasons)

    def _emit(self, kind: str, seat_ids: list[str], state: CandidateState, now: float,
              score: float, reasons: set[str]) -> dict:
        event_id = "evt_" + uuid.uuid4().hex[:12]
        start = state.since if state.since is not None else now
        all_reasons = sorted(set(reasons) | state.reasons)
        labels = [self._label(s) for s in seat_ids]
        event = {
            "id": event_id,
            "type": kind,
            "title": EVENT_TITLES.get(kind, kind),
            "seat_ids": seat_ids,
            "seat_labels": labels,
            "start_ts": round(start, 2),
            "end_ts": round(now, 2),
            "start_clock": fmt_clock(start),
            "end_clock": fmt_clock(now),
            "duration": round(now - start, 2),
            "confidence": round(float(score), 2),
            "reasons": all_reasons,
            "status": "pending",
            "note": "",
            "snapshot_path": None,
            "created_at": iso_now(),
        }
        state.emitted = True
        state.event_id = event_id
        state.last_update = now
        state.cooldown_until = now + self.cooldown
        return event

    def _on_false(self, state: CandidateState, now: float, kind: str, seat_ids: list[str],
                  score: float, reasons: set[str]) -> dict | None:
        if not state.active:
            return None
        if state.last_true is None:
            state.last_true = now
        if state.quiet_since is None:
            state.quiet_since = now
        if now - state.quiet_since < self.grace:
            return None
        update = None
        if state.emitted and state.event_id:
            end_ts = state.last_true
            update = {"id": state.event_id, "end_ts": round(end_ts, 2),
                      "duration": round(end_ts - (state.since or end_ts), 2),
                      "confidence": round(state.peak, 2)}
        state.active = False
        state.emitted = False
        state.event_id = None
        state.since = None
        state.last_true = None
        state.quiet_since = None
        state.reasons = set()
        state.peak = 0.0
        return update

    def debug_state(self) -> dict:
        return {
            "pairs": [{"key": p.key, "left": p.left, "right": p.right, "distance": p.distance} for p in self.pairs],
            "active": {k: {"active": v.active, "since": v.since, "emitted": v.emitted, "event_id": v.event_id,
                           "cooldown_until": v.cooldown_until} for k, v in self.states.items() if v.active or v.event_id},
        }
