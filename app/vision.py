from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from .events import Observation
from .face_detect import available as yunet_available
from .face_detect import detect_faces as yunet_detect_faces

# MediaPipe Tasks is imported lazily in VisionEngine so that the HTTP server can
# still start and show a useful error if the model/runtime is missing.
try:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_tasks
    from mediapipe.tasks.python import vision as mp_vision
except Exception as exc:  # pragma: no cover - exercised only on broken installs
    mp = None
    mp_tasks = None
    mp_vision = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


POSE_NOSE = 0
POSE_LEFT_EYE = 2
POSE_RIGHT_EYE = 5
POSE_LEFT_EAR = 7
POSE_RIGHT_EAR = 8
POSE_LEFT_SHOULDER = 11
POSE_RIGHT_SHOULDER = 12
POSE_LEFT_HIP = 23
POSE_RIGHT_HIP = 24

# Face Mesh lip landmarks (outer top/bottom, inner top/bottom, corners).
LIP_TOP_OUTER, LIP_BOTTOM_OUTER = 0, 17
LIP_TOP_INNER, LIP_BOTTOM_INNER = 13, 14
LIP_LEFT_CORNER, LIP_RIGHT_CORNER = 61, 291
FACE_NOSE = 1
FACE_LEFT_CHEEK, FACE_RIGHT_CHEEK = 234, 454


def assign_faces_to_seats(seats: list[dict], faces: list[dict]) -> dict[str, dict]:
    """Greedy one-to-one face -> seat matching using geometry only.

    Neighbouring seat crops overlap heavily in a dense back row.  Running
    FaceLandmarker independently per crop lets three seats select the same
    face, which looks like several people mouthing the same words.  Match each
    globally detected face to one expected head anchor instead; unmatched
    seats deliberately get no mouth signal.
    """
    if not seats or not faces:
        return {}
    pairs = []
    for si, seat in enumerate(seats):
        try:
            x1, y1, x2, y2 = (float(seat[k]) for k in ("x1", "y1", "x2", "y2"))
        except (KeyError, TypeError, ValueError):
            continue
        sw, sh = max(1e-4, x2 - x1), max(1e-4, y2 - y1)
        cx = (x1 + x2) / 2.0
        # Seat boxes extend below the head, so the expected face centre is in
        # the upper third.  Anchor tolerance scales with seat size.
        ay = y1 + 0.30 * sh
        for fi, face in enumerate(faces):
            try:
                fx, fy = float(face["cx"]), float(face["cy"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (x1 - 0.02 <= fx <= x2 + 0.02 and y1 - 0.02 <= fy <= y2 + 0.02):
                continue
            cost = ((fx - cx) / (0.50 * sw)) ** 2 + ((fy - ay) / (0.50 * sh)) ** 2
            if cost <= 2.0:
                pairs.append((cost, si, fi))
    pairs.sort(key=lambda item: item[0])
    used_seats: set[int] = set()
    used_faces: set[int] = set()
    out: dict[str, dict] = {}
    for _cost, si, fi in pairs:
        if si in used_seats or fi in used_faces:
            continue
        used_seats.add(si)
        used_faces.add(fi)
        out[str(seats[si].get("id"))] = faces[fi]
    return out


class VisionUnavailable(RuntimeError):
    pass


def _lm_xy(lm) -> tuple[float, float]:
    return float(lm.x), float(lm.y)


def _visible(lm, threshold: float = 0.35) -> bool:
    vis = getattr(lm, "visibility", None)
    if vis is None:
        return True
    try:
        return float(vis) >= threshold
    except (TypeError, ValueError):
        return True


def _dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


class VisionEngine:
    """Per-seat pose + face landmark analysis with MediaPipe Tasks (CPU).

    We deliberately analyse seat crops instead of relying on one global
    multi-person pose pass: in a 30–50 seat classroom small faces are hard to
    detect and tracking IDs are fragile, while the teacher has already told us
    where each seat is. A seat crop is still processed at the native camera
    resolution, just cropped and (if needed) upscaled.
    """

    def __init__(self, models_dir: Path, max_pose: int = 2, max_face: int = 2):
        if _IMPORT_ERROR is not None or mp is None:
            raise VisionUnavailable(f"MediaPipe 未安装或加载失败：{_IMPORT_ERROR}")
        self.models_dir = Path(models_dir)
        pose_model = self.models_dir / "pose_landmarker_lite.task"
        face_model = self.models_dir / "face_landmarker.task"
        if not pose_model.exists() or not face_model.exists():
            raise VisionUnavailable("模型文件缺失：请确认 models/pose_landmarker_lite.task 和 models/face_landmarker.task 存在")
        self._pose = mp_vision.PoseLandmarker.create_from_options(
            mp_vision.PoseLandmarkerOptions(
                base_options=mp_tasks.BaseOptions(model_asset_path=str(pose_model)),
                running_mode=mp_vision.RunningMode.IMAGE,
                num_poses=max(1, int(max_pose)),
                min_pose_detection_confidence=0.25,
                min_pose_presence_confidence=0.25,
                min_tracking_confidence=0.25,
            )
        )
        self._face = mp_vision.FaceLandmarker.create_from_options(
            mp_vision.FaceLandmarkerOptions(
                base_options=mp_tasks.BaseOptions(model_asset_path=str(face_model)),
                running_mode=mp_vision.RunningMode.IMAGE,
                num_faces=max(1, int(max_face)),
                min_face_detection_confidence=0.20,
                min_face_presence_confidence=0.20,
                min_tracking_confidence=0.20,
                output_face_blendshapes=True,
                output_facial_transformation_matrixes=False,
            )
        )
        self._last_latency_ms = 0.0
        self._prev_motion: dict[str, tuple[np.ndarray, float]] = {}
        # YuNet fallback only affects presence/face_visible (it never yields a
        # mouth signal). It is expensive on every seat whose MediaPipe face
        # failed; the pipeline disables it for large classes/offline passes.
        self.use_yunet_fallback = True
        # One-to-one face->seat assignment for the current frame.  The pipeline
        # calls begin_frame() once per frame; without it analyze_seat() keeps
        # the old per-seat crop behaviour (tests/tools can still call directly).
        self._frame_targets: dict[str, dict] = {}
        self._frame_targets_frame = None
        self._frame_targets_active = False
        # Turn/head pose changes slowly; cache raw Pose landmarks for ~1s
        # instead of running Pose on every seat at every 0.5s sample.
        self._pose_cache: dict[str, tuple[float, list]] = {}

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _to_mp_image(bgr: np.ndarray):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        return mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))

    def _expand(self, seat: dict, w: int, h: int) -> tuple[int, int, int, int, tuple[float, float, float, float]]:
        x1, y1, x2, y2 = (float(seat[k]) for k in ("x1", "y1", "x2", "y2"))
        sw, sh = x2 - x1, y2 - y1
        # Include the head and hands around the calibrated seat box.
        ex1 = max(0.0, x1 - 0.10 * sw)
        ex2 = min(1.0, x2 + 0.10 * sw)
        ey1 = max(0.0, y1 - 0.12 * sh)
        ey2 = min(1.0, y2 + 0.05 * sh)
        px1, py1 = int(round(ex1 * w)), int(round(ey1 * h))
        px2, py2 = int(round(ex2 * w)), int(round(ey2 * h))
        px1, px2 = max(0, min(w - 2, px1)), max(px1 + 2, min(w, px2))
        py1, py2 = max(0, min(h - 2, py1)), max(py1 + 2, min(h, py2))
        return px1, py1, px2, py2, (ex1, ey1, ex2, ey2)

    @staticmethod
    def _visibility_score(landmarks: list, indices: tuple[int, ...]) -> float:
        scores = []
        for idx in indices:
            if idx < len(landmarks):
                vis = getattr(landmarks[idx], "visibility", 1.0)
                try:
                    scores.append(float(vis))
                except (TypeError, ValueError):
                    scores.append(1.0)
        return float(sum(scores) / len(scores)) if scores else 0.0

    def _choose_pose(self, poses: list, crop_w: int, crop_h: int,
                     target_xy: tuple[float, float] | None = None):
        if not poses:
            return None
        target_x, target_y = target_xy if target_xy is not None else (0.5, 0.38)
        best, best_score = None, -1.0
        for pose in poses:
            if len(pose) <= POSE_RIGHT_EAR:
                continue
            nose = pose[POSE_NOSE]
            # Prefer a pose whose head is close to the seat's assigned face
            # (or the crop's upper-centre when no global assignment is active).
            dx = abs(float(nose.x) - target_x)
            dy = abs(float(nose.y) - target_y)
            vis = self._visibility_score(pose, (POSE_NOSE, POSE_LEFT_EYE, POSE_RIGHT_EYE,
                                                POSE_LEFT_EAR, POSE_RIGHT_EAR,
                                                POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER))
            score = vis - 0.8 * dx - 0.5 * dy
            if float(nose.x) < -0.15 or float(nose.x) > 1.15 or float(nose.y) < -0.15 or float(nose.y) > 1.25:
                score -= 0.7
            if score > best_score:
                best, best_score = pose, score
        return best

    def _turn_from_pose(self, pose) -> float | None:
        try:
            nose = pose[POSE_NOSE]
            ear_l, ear_r = pose[POSE_LEFT_EAR], pose[POSE_RIGHT_EAR]
            if _visible(ear_l) and _visible(ear_r):
                span = abs(float(ear_r.x) - float(ear_l.x))
                if span > 0.018:
                    mid = (float(ear_l.x) + float(ear_r.x)) / 2
                    return float(np.clip((float(nose.x) - mid) / span, -1.6, 1.6))
            sh_l, sh_r = pose[POSE_LEFT_SHOULDER], pose[POSE_RIGHT_SHOULDER]
            if _visible(sh_l) and _visible(sh_r):
                span = abs(float(sh_r.x) - float(sh_l.x))
                if span > 0.035:
                    mid = (float(sh_l.x) + float(sh_r.x)) / 2
                    return float(np.clip((float(nose.x) - mid) / span, -1.6, 1.6))
        except Exception:
            pass
        return None

    def _turn_from_face(self, face) -> float | None:
        try:
            nose = face[FACE_NOSE]
            left, right = face[FACE_LEFT_CHEEK], face[FACE_RIGHT_CHEEK]
            span = abs(float(right.x) - float(left.x))
            if span > 0.02:
                mid = (float(left.x) + float(right.x)) / 2
                return float(np.clip((float(nose.x) - mid) / span, -1.6, 1.6))
        except Exception:
            pass
        return None

    def _face_bbox(self, face) -> tuple[float, float, float, float]:
        xs = [float(p.x) for p in face]
        ys = [float(p.y) for p in face]
        x1, x2 = max(0.0, min(xs) - 0.08), min(1.0, max(xs) + 0.08)
        y1, y2 = max(0.0, min(ys) - 0.12), min(1.0, max(ys) + 0.12)
        return x1, y1, x2, y2

    def _head_bbox(self, pose) -> tuple[float, float, float, float] | None:
        pts = []
        for idx in (POSE_NOSE, POSE_LEFT_EYE, POSE_RIGHT_EYE, POSE_LEFT_EAR, POSE_RIGHT_EAR):
            if idx < len(pose) and _visible(pose[idx], 0.2):
                pts.append((float(pose[idx].x), float(pose[idx].y)))
        if not pts:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return max(0.0, min(xs) - 0.15), max(0.0, min(ys) - 0.20), min(1.0, max(xs) + 0.15), min(1.0, max(ys) + 0.35)

    def _mouth_geometry(self, face) -> float | None:
        """Lip opening from landmarks; works when jawOpen blendshape is ~0."""
        try:
            top = face[LIP_TOP_INNER]
            bottom = face[LIP_BOTTOM_INNER]
            left = face[LIP_LEFT_CORNER]
            right = face[LIP_RIGHT_CORNER]
            top_o, bottom_o = face[LIP_TOP_OUTER], face[LIP_BOTTOM_OUTER]
            width = _dist(_lm_xy(left), _lm_xy(right))
            if width > 1e-5:
                inner = _dist(_lm_xy(top), _lm_xy(bottom))
                outer = _dist(_lm_xy(top_o), _lm_xy(bottom_o))
                return float((inner + outer) / 2.0 / width)
        except Exception:
            pass
        return None

    def _mouth_open(self, face, blendshapes) -> float | None:
        jaw = None
        if blendshapes:
            for cat in blendshapes:
                name = str(getattr(cat, "category_name", "") or "")
                if name.lower() == "jawopen":
                    try:
                        jaw = float(cat.score)
                    except (TypeError, ValueError):
                        pass
                    break
        geo = self._mouth_geometry(face)
        if jaw is not None and geo is not None:
            # Some generated/blurred faces keep jawOpen near 0 while the lips
            # visibly move; take the stronger of the two signals.
            return max(jaw, geo)
        return jaw if jaw is not None else geo

    def _motion_probe(self, seat_id: str, crop: np.ndarray, ts: float) -> float | None:
        """Normalized upper-crop motion (mean abs diff scaled to 0.25 s)."""
        try:
            ch = crop.shape[0]
            upper = crop[: max(1, int(ch * 0.65))]
            small = cv2.cvtColor(cv2.resize(upper, (64, 64), interpolation=cv2.INTER_AREA),
                                 cv2.COLOR_BGR2GRAY).astype(np.float32)
            prev = self._prev_motion.get(seat_id)
            self._prev_motion[seat_id] = (small, float(ts))
            if prev is None:
                return None
            dt = float(ts) - prev[1]
            if dt <= 0.02:
                return None
            diff = float(np.mean(np.abs(small - prev[0])))
            return round(min(40.0, diff * 0.25 / max(0.08, dt)), 3)
        except Exception:
            return None

    def _choose_face(self, faces: list, blendshapes: list, nose_xy: tuple[float, float] | None):
        if not faces:
            return None, None
        best_i, best_score = 0, -1e9
        target = nose_xy or (0.5, 0.36)
        for i, face in enumerate(faces):
            xs = [float(p.x) for p in face]
            ys = [float(p.y) for p in face]
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            score = -((cx - target[0]) ** 2 + (cy - target[1]) ** 2) ** 0.5
            if score > best_score:
                best_i, best_score = i, score
        bs = blendshapes[best_i] if blendshapes and best_i < len(blendshapes) else None
        return faces[best_i], bs

    @staticmethod
    def _enhance_crop(crop: np.ndarray) -> np.ndarray:
        """Local contrast + unsharp mask for soft/low-resolution seat crops."""
        try:
            lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)
            l_ch, a_ch, b_ch = cv2.split(lab)
            l_ch = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l_ch)
            out = cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
            blur = cv2.GaussianBlur(out, (0, 0), 1.1)
            return cv2.addWeighted(out, 1.45, blur, -0.45, 0)
        except Exception:
            return crop

    # -------------------------------------------------------------- public
    def compute_face_targets(self, frame: np.ndarray, seats: list[dict]) -> dict[str, dict]:
        """Return one-to-one face targets without changing analyze_seat state."""
        if frame is None or not seats:
            return {}
        try:
            faces = yunet_detect_faces(frame)
        except Exception:
            faces = []
        if not faces:
            return {}
        return assign_faces_to_seats(seats, faces)

    def set_frame_targets(self, frame: np.ndarray, targets: dict[str, dict]) -> None:
        """Use targets computed in another process/frame (parallel workers)."""
        self._frame_targets = dict(targets)
        self._frame_targets_frame = frame
        self._frame_targets_active = bool(self._frame_targets)

    def begin_frame(self, frame: np.ndarray, seats: list[dict]) -> None:
        """Precompute one-to-one face targets for every seat in this frame."""
        self._frame_targets = {}
        self._frame_targets_frame = None
        self._frame_targets_active = False
        if frame is None or not seats:
            return
        targets = self.compute_face_targets(frame, seats)
        if not targets:
            return
        self._frame_targets = targets
        self._frame_targets_frame = frame
        self._frame_targets_active = True

    def analyze_seat(self, frame: np.ndarray, seat: dict, ts: float) -> Observation:
        h, w = frame.shape[:2]
        px1, py1, px2, py2, (ex1, ey1, ex2, ey2) = self._expand(seat, w, h)
        crop = frame[py1:py2, px1:px2]
        if crop.size == 0:
            return Observation(seat_id=seat["id"], ts=ts)
        mapping_active = bool(self._frame_targets_active and frame is self._frame_targets_frame)
        target = self._frame_targets.get(str(seat.get("id"))) if mapping_active else None
        target_xy = None
        if target is not None:
            target_xy = ((float(target["cx"]) * w - px1) / max(1, px2 - px1),
                         (float(target["cy"]) * h - py1) / max(1, py2 - py1))
        motion_value = self._motion_probe(seat["id"], crop, ts)
        ch, cw = crop.shape[:2]
        # Face Landmarker is noticeably more reliable at >= 400 px crop height
        # (a 360 px downscale missed clear faces in the sample video).
        scale_h = 480.0 / ch if ch < 480 else (720.0 / ch if ch > 720 else 1.0)
        if abs(scale_h - 1.0) > 0.01:
            crop = cv2.resize(crop, (max(2, int(round(cw * scale_h))), max(2, int(round(ch * scale_h)))),
                              interpolation=cv2.INTER_LINEAR)
        mp_image = self._to_mp_image(crop)

        pose = None
        face = None
        face_bs = None
        cached_pose = self._pose_cache.get(seat["id"])
        if cached_pose is not None and 0.0 <= ts - cached_pose[0] < 0.9:
            poses = cached_pose[1]
        else:
            try:
                pose_result = self._pose.detect(mp_image)
                poses = getattr(pose_result, "pose_landmarks", None) or []
            except Exception:
                poses = []
            self._pose_cache[seat["id"]] = (ts, poses)
        if poses:
            pose = self._choose_pose(poses, crop.shape[1], crop.shape[0], target_xy)
        if mapping_active and target is None:
            # Another seat (or no seat) owns the only visible face here; do not
            # let this crop duplicate a neighbour's mouth/turn evidence.
            face, face_bs = None, None
        else:
            face_target = target_xy
            if face_target is None:
                nose_xy = None
                if pose is not None and len(pose) > POSE_NOSE:
                    nose_xy = (float(pose[POSE_NOSE].x), float(pose[POSE_NOSE].y))
                face_target = nose_xy
            try:
                face_result = self._face.detect(mp_image)
                faces = getattr(face_result, "face_landmarks", None) or []
                blendshapes = getattr(face_result, "face_blendshapes", None) or []
                face, face_bs = self._choose_face(faces, blendshapes, face_target)
            except Exception:
                face, face_bs = None, None

        # Low-resolution / blurred camera fallback: if MediaPipe found no face
        # landmarks, try an enhanced copy and then YuNet (detection only).
        if face is None and not (mapping_active and target is None):
            try:
                enh = self._enhance_crop(crop)
                enh_mp = self._to_mp_image(enh)
                face_result2 = self._face.detect(enh_mp)
                faces2 = getattr(face_result2, "face_landmarks", None) or []
                blendshapes2 = getattr(face_result2, "face_blendshapes", None) or []
                face_target2 = target_xy
                if face_target2 is None:
                    nose_xy2 = None
                    if pose is not None and len(pose) > POSE_NOSE:
                        nose_xy2 = (float(pose[POSE_NOSE].x), float(pose[POSE_NOSE].y))
                    face_target2 = nose_xy2
                face, face_bs = self._choose_face(faces2, blendshapes2, face_target2)
            except Exception:
                face, face_bs = None, None

        fallback_face_box = None
        if face is None and not (mapping_active and target is None) and self.use_yunet_fallback and yunet_available():
            try:
                found = yunet_detect_faces(crop)
            except Exception:
                found = []
            best = None
            if found:
                # Pick the face nearest to the detected nose (if any), else the
                # largest/highest-confidence box.
                nose_crop = target_xy
                if nose_crop is None and pose is not None and len(pose) > POSE_NOSE:
                    nose_crop = (float(pose[POSE_NOSE].x), float(pose[POSE_NOSE].y))
                def _rank(f):
                    if nose_crop is not None:
                        cx, cy = f.get("cx", (f["x1"] + f["x2"]) / 2), f.get("cy", (f["y1"] + f["y2"]) / 2)
                        return ((cx - nose_crop[0]) ** 2 + (cy - nose_crop[1]) ** 2)
                    return -float(f.get("score", 0)) * (f["x2"] - f["x1"]) * (f["y2"] - f["y1"])
                best = min(found, key=_rank)
            if best is not None:
                fallback_face_box = (
                    ex1 + float(best["x1"]) * (ex2 - ex1),
                    ey1 + float(best["y1"]) * (ey2 - ey1),
                    ex1 + float(best["x2"]) * (ex2 - ex1),
                    ey1 + float(best["y2"]) * (ey2 - ey1),
                )

        present = pose is not None or face is not None or fallback_face_box is not None
        if not present:
            return Observation(seat_id=seat["id"], ts=ts, present=False)

        turn = None
        if pose is not None:
            turn = self._turn_from_pose(pose)
        if turn is None and face is not None:
            turn = self._turn_from_face(face)

        mouth = self._mouth_open(face, face_bs) if face is not None else None
        face_box = None
        if face is not None:
            fx1, fy1, fx2, fy2 = self._face_bbox(face)
            face_box = (ex1 + fx1 * (ex2 - ex1), ey1 + fy1 * (ey2 - ey1),
                        ex1 + fx2 * (ex2 - ex1), ey1 + fy2 * (ey2 - ey1))
        elif fallback_face_box is not None:
            face_box = fallback_face_box
        head_box = None
        if pose is not None:
            hb = self._head_bbox(pose)
            if hb:
                hx1, hy1, hx2, hy2 = hb
                head_box = (ex1 + hx1 * (ex2 - ex1), ey1 + hy1 * (ey2 - ey1),
                            ex1 + hx2 * (ex2 - ex1), ey1 + hy2 * (ey2 - ey1))

        return Observation(
            seat_id=seat["id"], ts=ts, present=True,
            face_visible=face is not None or fallback_face_box is not None,
            mouth_open=mouth, turn=turn, face_box=face_box, head_box=head_box,
            pose_seen=pose is not None, face_seen=face is not None or fallback_face_box is not None,
            motion=motion_value,
        )

    def detect_people(self, frame: np.ndarray) -> list[dict]:
        """Suggest person boxes from a still frame (for auto-seat assistance)."""
        h, w = frame.shape[:2]
        mp_image = self._to_mp_image(frame)
        try:
            result = self._pose.detect(mp_image)
        except Exception:
            return []
        people = []
        for pose in getattr(result, "pose_landmarks", None) or []:
            if len(pose) < 13:
                continue
            pts = []
            for idx, lm in enumerate(pose):
                if idx in (0, 2, 5, 7, 8, 11, 12, 23, 24) and _visible(lm, 0.25):
                    pts.append((float(lm.x), float(lm.y)))
            if len(pts) < 2:
                continue
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            # The calibrated seat should include the person's head + desk area.
            x1 = max(0.0, min(xs) - 0.05)
            x2 = min(1.0, max(xs) + 0.05)
            y1 = max(0.0, min(ys) - 0.06)
            y2 = min(1.0, max(ys) + 0.22)
            if x2 - x1 < 0.05 or y2 - y1 < 0.12:
                continue
            people.append({"x1": round(x1, 4), "y1": round(y1, 4), "x2": round(x2, 4), "y2": round(y2, 4),
                           "cx": round((x1 + x2) / 2, 4), "cy": round((y1 + y2) / 2, 4)})
        people.sort(key=lambda p: (round(p["cy"], 1), p["cx"]))
        return people

    def close(self) -> None:
        for obj in (getattr(self, "_pose", None), getattr(self, "_face", None)):
            try:
                if obj is not None:
                    obj.close()
            except Exception:
                pass
