from __future__ import annotations

import logging
import math
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from .audio import AudioMonitor
from .autocalib import auto_seats, recognize_seats
from .config import (MODELS_DIR, masked_source, source_label)
from .draw import draw_live_overlay, face_boxes_for_frame, pixelate_frame
from .events import Observation, TalkingEventEngine
from .store import Store
from .util import fmt_clock, iso_now, mask_url
from .video_source import VideoSource, grab_preview_frame
from .vision import VisionEngine, VisionUnavailable
from .vision_parallel import ParallelVisionPool, auto_worker_count

log = logging.getLogger("classroom.observer")

MAX_WIDTH = 1600


def fit_frame(frame: np.ndarray, max_width: int = MAX_WIDTH) -> np.ndarray:
    h, w = frame.shape[:2]
    if w <= max_width:
        return frame
    scale = max_width / float(w)
    return cv2.resize(frame, (max_width, max(2, int(round(h * scale)))), interpolation=cv2.INTER_AREA)


def _idle_source_desc(cfg: dict) -> dict:
    return {
        "type": cfg["source"]["type"],
        "label": source_label(cfg),
        "uri": masked_source(cfg),
        "connected": False,
        "width": 0,
        "height": 0,
        "fps": None,
        "error": "",
        "ended": False,
    }


class Pipeline:
    def __init__(self, store: Store, cfg: dict):
        self.store = store
        self.cfg = cfg
        self._lock = threading.RLock()
        self._run_lock = threading.Lock()
        self._preview_lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._evidence_lock = threading.Lock()
        self.running = False
        self.session_id: str | None = None
        self.session_started_at: str | None = None
        self.session_ended_at: str | None = None
        self.session_started_ts: float | None = None
        self.source: VideoSource | None = None
        self.audio: AudioMonitor | None = None
        self.vision: VisionEngine | None = None
        self.vision_error: str | None = None
        self.engine: TalkingEventEngine | None = None
        self._parallel_pool: ParallelVisionPool | None = None
        self.worker: threading.Thread | None = None
        self._stop_event = threading.Event()
        self.latest_obs: dict[str, Observation] = {}
        self.active_seats: list[str] = []
        self.active_pairs: list[dict] = []
        self.audio_state = {"available": None, "mode": "idle", "speech": False, "db": None,
                            "noise_floor": None, "reason": "尚未开始观察", "ended": False}
        self.source_desc = _idle_source_desc(cfg)
        self.latest_jpeg: bytes | None = None
        self.latest_clean_jpeg: bytes | None = None
        self.preview_jpeg: bytes | None = None
        self.preview_frame: np.ndarray | None = None
        self.preview_error = ""
        self.preview_ts = 0.0
        self.pending_evidence: dict[str, tuple[bytes, float]] = {}
        self.last_error = ""
        self.ended_reason = ""
        self._last_processed: dict[str, float] = {}
        self._last_loop_ms = 0.0
        self._finalized = True

    # ------------------------------------------------------------ lifecycle
    def _ensure_vision(self) -> bool:
        if self.vision is not None:
            return True
        try:
            self.vision = VisionEngine(MODELS_DIR)
            self.vision_error = None
            return True
        except VisionUnavailable as exc:
            self.vision_error = str(exc)
            self.last_error = str(exc)
            log.error("vision init failed: %s", exc)
            return False
        except Exception as exc:
            self.vision_error = f"视觉模型初始化失败（{type(exc).__name__}）"
            self.last_error = self.vision_error
            log.exception("vision init failed")
            return False

    def _start_parallel_pool(self, seats: list[dict]) -> bool:
        """Start one independent MediaPipe stack per row/column seat group."""
        if self._parallel_pool is not None:
            return True
        if not seats:
            return False
        analysis = self.cfg.get("analysis", {})
        workers = auto_worker_count(seats, int(analysis.get("parallel_workers", 0) or 0))
        if workers <= 1 or len(seats) < 8:
            return False
        pool = ParallelVisionPool(
            seats, MODELS_DIR, workers=workers,
            axis=str(analysis.get("parallel_axis", "auto")),
            use_fallback=False,
        )
        try:
            pool.start()
        except Exception:
            log.exception("parallel vision pool start failed; using single-thread path")
            pool.stop()
            return False
        self._parallel_pool = pool
        log.info("parallel vision pool started: %d workers, axis=%s, groups=%s",
                 len(pool.groups), analysis.get("parallel_axis", "auto"),
                 [len(g) for g in pool.groups])
        return True

    def _stop_parallel_pool(self) -> None:
        pool = self._parallel_pool
        self._parallel_pool = None
        if pool is not None:
            try:
                pool.stop()
            except Exception:
                log.exception("parallel vision pool stop failed")

    def start(self) -> tuple[bool, str]:
        with self._run_lock:
            with self._lock:
                if self.running:
                    return False, "正在观察中"
            if not self._ensure_vision():
                return False, self.vision_error or "视觉模型不可用"
            cfg = self.cfg
            seats = cfg.get("seats", [])
            # Large classes / offline passes are throughput-bound. The YuNet
            # fallback only sets "someone/face present" and never supplies a
            # mouth cue, so skip its expensive per-seat call there; keep it for
            # small live classes where the presence check is still cheap.
            try:
                offline_file = (cfg.get("source", {}).get("type") == "file"
                                and bool(cfg.get("analysis", {}).get("offline_accelerated", True)))
                self.vision.use_yunet_fallback = not (offline_file or len(seats) >= 16)
            except Exception:
                pass
            source = VideoSource(cfg)
            if not source.open():
                self.last_error = source.error or "无法打开视频源"
                with self._lock:
                    self.source_desc = source.describe()
                return False, self.last_error

            audio = AudioMonitor(cfg)
            audio.start()
            # Give FFmpeg a moment to reveal whether the stream has audio.
            deadline = time.monotonic() + 3.0
            while audio.available is None and time.monotonic() < deadline:
                time.sleep(0.08)

            self.engine = TalkingEventEngine(seats, cfg["analysis"])
            session_id = self.store.create_session(source_label(cfg), seats, cfg)
            self._stop_event.clear()
            self._finalized = False
            with self._lock:
                self.source = source
                self.audio = audio
                self.running = True
                self.session_id = session_id
                self.session_started_at = iso_now()
                self.session_ended_at = None
                self.session_started_ts = time.time()
                self.source_desc = source.describe()
                self.audio_state = audio.state()
                self.latest_obs = {}
                self.active_seats = []
                self.active_pairs = []
                self.latest_jpeg = None
                self.last_error = ""
                self.ended_reason = ""
                self._last_processed = {}
                self.offline_progress = 0.0
                self.pending_evidence.clear()
            self.worker = threading.Thread(target=self._run, name="observer-pipeline", daemon=True)
            self.worker.start()
            log.info("session %s started: %s, %d seats, audio=%s", session_id, source_label(cfg), len(seats),
                     audio.state().get("mode"))
            return True, ""

    def stop(self) -> tuple[bool, str]:
        with self._run_lock:
            worker = self.worker
            if worker is None:
                with self._lock:
                    self.running = False
                return True, ""
            self._stop_event.set()
            worker.join(timeout=3.0)
            if worker.is_alive():
                # A live read can block; closing the capture usually unblocks it.
                src = self.source
                if src is not None:
                    try:
                        src.close()
                    except Exception:
                        pass
                worker.join(timeout=2.0)
            if worker.is_alive():
                self._finalize()
            self.worker = None
        return True, ""

    def shutdown(self) -> None:
        try:
            if self.running:
                self.stop()
        finally:
            self._stop_parallel_pool()
            if self.vision is not None:
                try:
                    self.vision.close()
                except Exception:
                    pass
                self.vision = None

    def set_config(self, cfg: dict, reset_preview: bool = False) -> None:
        with self._lock:
            if self.running:
                raise RuntimeError("请先停止观察再修改设置")
            old_source = self.cfg.get("source", {}) if isinstance(self.cfg, dict) else {}
            self.cfg = cfg
            self.engine = TalkingEventEngine(cfg.get("seats", []), cfg["analysis"])
            self.source_desc = _idle_source_desc(cfg)
            self.last_error = ""
            if self.audio is None:
                self.audio_state = {"available": None, "mode": "idle", "speech": False, "db": None,
                                    "noise_floor": None, "reason": "尚未开始观察", "ended": False}
            if reset_preview or old_source != cfg.get("source"):
                self.preview_jpeg = None
                self.preview_frame = None
                self.preview_error = ""

    # --------------------------------------------------------------- preview
    def refresh_preview(self) -> tuple[bytes | None, str]:
        with self._preview_lock:
            with self._lock:
                if self.running:
                    return self.preview_jpeg, "观察进行中，无法抓拍；请先停止观察"
                cfg = self.cfg
            frame, err = grab_preview_frame(cfg)
            if frame is None:
                self.preview_error = err or "抓拍失败"
                with self._lock:
                    self.last_error = self.preview_error
                    if self.source_desc.get("type") == "rtsp":
                        self.source_desc["error"] = self.preview_error
                return None, self.preview_error
            arr = fit_frame(frame)
            ok, buf = cv2.imencode(".jpg", arr, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            if not ok:
                self.preview_error = "抓拍画面编码失败"
                return None, self.preview_error
            self.preview_jpeg = buf.tobytes()
            self.preview_frame = arr
            self.preview_error = ""
            self.preview_ts = time.time()
            with self._lock:
                self.last_error = ""
                if self.source_desc.get("type") == "rtsp":
                    self.source_desc["error"] = ""
            return self.preview_jpeg, ""

    def auto_calibrate(self) -> tuple[list[dict], dict]:
        """Suggest seats from the current preview still (does not save them)."""
        if self.running:
            raise RuntimeError("请先停止观察再标定座位")
        with self._preview_lock:
            frame = self.preview_frame
            data = self.preview_jpeg
        if frame is None:
            if not data:
                data, err = self.refresh_preview()
                if not data:
                    raise RuntimeError(err or "还没有可用画面，请先抓拍当前画面")
                with self._preview_lock:
                    frame = self.preview_frame
            if frame is None:
                arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if arr is None:
                    raise RuntimeError("抓拍画面解码失败")
            else:
                arr = frame
        else:
            arr = frame
        seats, meta = auto_seats(arr)
        meta["preview_ts"] = self.preview_ts
        return seats, meta

    def recognize_seats(self) -> tuple[list[dict], dict]:
        """Suggest seats from faces + people + chairs (reviewable candidates)."""
        if self.running:
            raise RuntimeError("请先停止观察再标定座位")
        with self._preview_lock:
            frame = self.preview_frame
            data = self.preview_jpeg
        if frame is None:
            if not data:
                data, err = self.refresh_preview()
                if not data:
                    raise RuntimeError(err or "还没有可用画面，请先抓拍当前画面")
                with self._preview_lock:
                    frame = self.preview_frame
            if frame is None:
                arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if arr is None:
                    raise RuntimeError("抓拍画面解码失败")
            else:
                arr = frame
        else:
            arr = frame
        seats, meta = recognize_seats(arr)
        meta["preview_ts"] = self.preview_ts
        return seats, meta

    def set_alerts_enabled(self, enabled: bool) -> None:
        with self._lock:
            self.cfg.setdefault("analysis", {})["alerts_enabled"] = bool(enabled)

    def clear_data(self) -> None:
        if self.running:
            self.stop()
        self.store.clear_all()
        with self._lock:
            self.session_id = None
            self.session_started_at = None
            self.session_ended_at = None
            self.session_started_ts = None
            self.latest_obs = {}
            self.active_seats = []
            self.active_pairs = []
            self.last_error = ""
            self.ended_reason = ""
        with self._evidence_lock:
            self.pending_evidence.clear()

    # -------------------------------------------------------------- evidence
    def _make_evidence(self, frame: np.ndarray, event: dict, latest_obs: dict, audio_state: dict) -> bytes | None:
        try:
            privacy = self.cfg.get("privacy", {})
            blur = bool(privacy.get("blur_faces", True))
            base = frame.copy()
            if blur:
                boxes = face_boxes_for_frame(self.cfg.get("seats", []), latest_obs, prefer_face=True)
                base = pixelate_frame(base, boxes)
            annotated = draw_live_overlay(
                base, self.cfg.get("seats", []), latest_obs, event.get("seat_ids", []), audio_state,
                source_label(self.cfg), running=True, evidence_now=event.get("start_ts"), evidence_face_blurred=blur,
            )
            ok, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 78])
            return buf.tobytes() if ok else None
        except Exception:
            log.exception("failed to build evidence image")
            return None

    def take_evidence(self, event_id: str) -> bytes | None:
        with self._evidence_lock:
            item = self.pending_evidence.pop(event_id, None)
        return item[0] if item else None

    def drop_evidence(self, event_id: str) -> None:
        with self._evidence_lock:
            self.pending_evidence.pop(event_id, None)

    def _prune_evidence(self) -> None:
        hold = float(self.cfg.get("analysis", {}).get("evidence_hold_seconds", 180.0))
        now = time.time()
        with self._evidence_lock:
            for key in [k for k, (_, ts) in self.pending_evidence.items() if now - ts > hold]:
                self.pending_evidence.pop(key, None)
            while len(self.pending_evidence) > 80:
                oldest = min(self.pending_evidence, key=lambda k: self.pending_evidence[k][1])
                self.pending_evidence.pop(oldest, None)

    def review_event(self, event_id: str, action: str, note: str = "") -> dict | None:
        event = self.store.get_event(event_id)
        if not event:
            return None
        action_norm = str(action or "").strip().lower()
        is_confirm = action_norm in ("confirm", "confirmed", "关注")
        snapshot_path = None
        if is_confirm:
            data = self.take_evidence(event_id)
            if data and self.cfg.get("privacy", {}).get("save_snapshot_on_confirm", True):
                path = self.store.evidence_path_for(event["session_id"], event_id)
                try:
                    path.write_bytes(data)
                    snapshot_path = self.store.relative_evidence_path(path)
                except OSError:
                    log.exception("failed to write evidence snapshot")
        else:
            self.drop_evidence(event_id)
        return self.store.review_event(event_id, action, note=note, snapshot_path=snapshot_path)

    # ------------------------------------------------------------------ run
    def _analyze(self, frame: np.ndarray, now: float, offline: bool = False) -> None:
        cfg = self.cfg
        seats = cfg.get("seats", [])
        audio = self.audio
        engine = self.engine
        if engine is None:
            return
        latest = self.latest_obs
        if seats:
            if offline:
                targets = list(seats)
            else:
                n = len(seats)
                # Keep the total inference budget bounded on a CPU-only office PC.
                # Small classes are sampled ~every 0.8s; large classes round-robin
                # at a fixed total rate, and the event engine widens its evidence
                # window accordingly.  A parallel pool can afford a higher rate.
                rate = min(10.0, max(8.0, n / 0.8))       # seat analyses per second
                if self._parallel_pool is not None:
                    rate = min(80.0, max(rate, 40.0))
                seat_interval = max(0.65, n / rate)
                max_per_tick = max(1, int(math.ceil(rate / max(2.0, float(cfg["analysis"].get("fps", 5.0))))))
                due = [s for s in seats if now - self._last_processed.get(s.get("id"), 0.0) >= seat_interval]
                due.sort(key=lambda s: self._last_processed.get(s.get("id"), 0.0))
                targets = due[:max_per_tick]
            parallel_done = False
            pool = self._parallel_pool
            if pool is not None and targets and hasattr(self.vision, "compute_face_targets"):
                try:
                    targets_map = self.vision.compute_face_targets(frame, seats)
                    parallel_obs = pool.analyze(
                        frame, targets_map, now,
                        seat_ids=[str(s.get("id")) for s in targets],
                    )
                    for obs in parallel_obs:
                        latest[obs.seat_id] = obs
                        self._last_processed[obs.seat_id] = now
                    parallel_done = True
                except Exception:
                    log.exception("parallel vision failed; falling back to single-thread path")
                    self._stop_parallel_pool()
            if not parallel_done:
                if hasattr(self.vision, "begin_frame"):
                    try:
                        # One-to-one face targets stop overlapping back-row crops
                        # from all selecting the same face (and creating duplicate
                        # mouth/turn evidence).
                        self.vision.begin_frame(frame, seats)
                    except Exception:
                        log.exception("global face assignment failed")
                for seat in targets:
                    try:
                        obs = self.vision.analyze_seat(frame, seat, now)
                    except Exception:
                        log.exception("seat analysis failed for %s", seat.get("id"))
                        continue
                    latest[seat["id"]] = obs
                    self._last_processed[seat["id"]] = now
        observations = [latest[s["id"]] for s in seats if s["id"] in latest]
        if offline:
            # Offline analysis has no aligned live audio; use the validated
            # ambient-audio behaviour (visual pairs allowed, singles gated).
            audio_available = True
            audio_recent = False
            audio_state = {"available": True, "mode": "offline", "speech": False,
                           "db": None, "noise_floor": None, "reason": "离线视频分析：不依赖音频定位",
                           "ended": False}
        else:
            audio_available = bool(audio is not None and audio.available is True)
            audio_recent = bool(audio_available and audio is not None and audio.recent_active(now))
            audio_state = audio.state() if audio is not None else {"available": None, "mode": "idle"}
        result = engine.update(observations, now, audio_available, audio_recent)
        alerts_enabled = bool(cfg.get("analysis", {}).get("alerts_enabled", True))
        for event in result.new_events:
            if not alerts_enabled:
                continue
            data = self._make_evidence(frame, event, latest, audio_state)
            if data:
                with self._evidence_lock:
                    self.pending_evidence[event["id"]] = (data, time.time())
            saved = self.store.add_event(self.session_id or "", event)
            log.info("event %s: %s %s conf=%.2f", saved.get("id"), saved.get("title"),
                     " / ".join(saved.get("seat_labels", [])), float(saved.get("confidence", 0)))
        for update in result.updates:
            self.store.update_event_progress(update["id"], update["end_ts"], update["duration"],
                                             update.get("confidence"))
        with self._lock:
            self.active_seats = result.active_seats
            self.active_pairs = result.active_pairs
            self.latest_obs = dict(latest)
            self.audio_state = audio_state
        self._prune_evidence()

    def _run(self) -> None:
        cfg = self.cfg
        source = self.source
        audio = self.audio
        seats = cfg.get("seats", [])
        fps = float(cfg["analysis"].get("fps", 5.0))
        target = 1.0 / max(2.0, fps)
        label = source_label(cfg)
        try:
            if (self.source is not None and self.source.kind == "file"
                    and bool(cfg.get("analysis", {}).get("offline_accelerated", True))):
                self._run_offline()
                return
            self._start_parallel_pool(seats)
            while not self._stop_event.is_set():
                loop_start = time.monotonic()
                frame, _ = source.read()
                if frame is None:
                    if self._stop_event.is_set():
                        break
                    if source.kind == "file" and source.ended:
                        self.ended_reason = "视频播放结束"
                        break
                    with self._lock:
                        self.source_desc = source.describe()
                    if source.kind in ("rtsp", "webcam"):
                        log.warning("source disconnected, reconnecting: %s", mask_url(str(source.uri)))
                        if source.reconnect():
                            log.info("source reconnected")
                            continue
                        time.sleep(0.8)
                        continue
                    time.sleep(0.2)
                    continue
                frame = fit_frame(frame)
                now = time.time()
                self._analyze(frame, now)
                with self._lock:
                    audio_state = self.audio_state
                    active = self.active_seats
                    latest = self.latest_obs
                # Clean feed for the native "student mode" window / Android:
                # no seat boxes, alert labels or evidence overlays.
                clean_ok, clean_buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                if clean_ok:
                    with self._frame_lock:
                        self.latest_clean_jpeg = clean_buf.tobytes()
                annotated = draw_live_overlay(frame, seats, latest, active, audio_state, label, running=True)
                ok, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
                if ok:
                    with self._frame_lock:
                        self.latest_jpeg = buf.tobytes()
                with self._lock:
                    self.source_desc = source.describe()
                elapsed = time.monotonic() - loop_start
                self._last_loop_ms = round(elapsed * 1000.0, 1)
                if elapsed < target:
                    self._stop_event.wait(min(0.25, target - elapsed))
        except Exception as exc:
            self.last_error = f"分析线程异常：{type(exc).__name__}: {exc}"
            log.exception("pipeline error")
        finally:
            self._stop_parallel_pool()
            self._finalize()

    def _run_offline(self) -> None:
        """Deterministic offline pass over an uploaded video at 0.5 s steps.

        Playback length no longer limits how many samples each seat gets. All
        seats are sampled at the same video timestamps so dense-class evidence
        windows are actually populated (the live loop is CPU-throughput bound).
        """
        cfg = self.cfg
        source = self.source
        seats = cfg.get("seats", [])
        label = source_label(cfg)
        cap = getattr(source, "cap", None)
        if cap is None:
            self.ended_reason = "离线分析失败：视频未打开"
            return
        fps = max(1.0, float(getattr(source, "fps", 0.0) or 25.0))
        total = int(getattr(source, "total_frames", 0) or 0)
        step = max(1, int(round(fps * 0.5)))
        total_samples = max(1, int(math.ceil(total / step))) if total > 0 else 0
        base = time.time()
        idx = 0
        sample_no = 0
        next_sample = 0
        self._start_parallel_pool(seats)
        try:
            while not self._stop_event.is_set():
                ok, frame = cap.read()
                if not ok:
                    break
                if idx < next_sample:
                    idx += 1
                    continue
                frame = fit_frame(frame)
                now = base + sample_no * 0.5
                self._analyze(frame, now, offline=True)
                pct = (min(1.0, sample_no / total_samples) if total_samples else 0.0)
                with self._lock:
                    self.offline_progress = pct
                    audio_state = self.audio_state
                    active = self.active_seats
                    latest = self.latest_obs
                clean_ok, clean_buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                if clean_ok:
                    with self._frame_lock:
                        self.latest_clean_jpeg = clean_buf.tobytes()
                annotated = draw_live_overlay(
                    frame, seats, latest, active, audio_state,
                    f"离线分析 {int(round(pct * 100))}%", running=True,
                )
                ok, buf = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
                if ok:
                    with self._frame_lock:
                        self.latest_jpeg = buf.tobytes()
                with self._lock:
                    self.source_desc = source.describe()
                sample_no += 1
                next_sample = sample_no * step
                idx += 1
        except Exception as exc:
            self.last_error = f"离线分析异常：{type(exc).__name__}: {exc}"
            log.exception("offline analysis failed")
        finally:
            self._stop_parallel_pool()
            if self._stop_event.is_set():
                self.ended_reason = "离线分析已停止"
            elif not self.last_error:
                self.ended_reason = "离线分析完成"

    def _finalize(self) -> None:
        with self._lock:
            if self._finalized:
                return
            self._finalized = True
            running = self.running
            self.running = False
            self.session_ended_at = iso_now()
            src = self.source
            audio = self.audio
            self.active_seats = []
            self.active_pairs = []
            self.latest_obs = {}
            if src is not None:
                try:
                    self.source_desc = src.describe()
                except Exception:
                    pass
            if audio is not None:
                try:
                    self.audio_state = audio.state()
                except Exception:
                    pass
            session_id = self.session_id
        if src is not None:
            try:
                src.close()
            except Exception:
                pass
        if audio is not None:
            try:
                audio.stop()
            except Exception:
                pass
        if session_id:
            try:
                self.store.end_session(session_id)
            except Exception:
                log.exception("failed to end session")
        # Keep pending evidence in memory (never on disk) briefly after stopping
        # so the teacher can still confirm the last alerts. It is cleared when a
        # new session starts, when data is cleared, or after evidence_hold_seconds.
        if running:
            log.info("session %s stopped (%s)", session_id, self.ended_reason or "stopped")

    # ----------------------------------------------------------------- state
    def state(self) -> dict:
        with self._lock:
            now = time.time()
            running = self.running
            if running and self.session_started_ts:
                elapsed = max(0.0, now - self.session_started_ts)
            else:
                elapsed = 0.0
            source = dict(self.source_desc)
            audio = dict(self.audio_state)
            session = {
                "id": self.session_id,
                "started_at": self.session_started_at,
                "ended_at": self.session_ended_at,
                "running": running,
                "elapsed_seconds": round(elapsed, 1),
            }
            return {
                "running": running,
                "session": session,
                "source": source,
                "audio": audio,
                "seats_count": len(self.cfg.get("seats", [])),
                "needs_calibration": not bool(self.cfg.get("seats")),
                "active_seats": list(self.active_seats),
                "active_pairs": list(self.active_pairs),
                "model_ready": self.vision is not None,
                "vision_error": self.vision_error,
                "alerts_enabled": bool(self.cfg.get("analysis", {}).get("alerts_enabled", True)),
                "last_error": self.last_error,
                "ended_reason": self.ended_reason,
                "preview_available": self.preview_jpeg is not None,
                "preview_error": self.preview_error,
                "preview_ts": self.preview_ts,
                "loop_ms": self._last_loop_ms,
                "offline_progress": getattr(self, "offline_progress", 0.0),
            }

    def latest_frame(self) -> bytes | None:
        with self._frame_lock:
            return self.latest_jpeg

    def latest_clean_frame(self) -> bytes | None:
        with self._frame_lock:
            return self.latest_clean_jpeg
