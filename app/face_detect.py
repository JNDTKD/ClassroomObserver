"""Low-resolution / blur-tolerant face *detection* (no identity recognition).

YuNet (OpenCV Zoo, MIT) is much better than Haar cascades at tiny, blurred
classroom faces.  We run it on an upscaled and contrast/sharpened copy of the
frame, and combine both results.  The caller gets only face boxes; no
embedding, no identity, no face database is created.
"""
from __future__ import annotations

from statistics import median

import cv2
import numpy as np

from .config import MODELS_DIR

_MODEL_NAME = "face_detection_yunet_2023mar.onnx"
_DETECTOR = None
_LOAD_FAILED = False


def available() -> bool:
    return not _LOAD_FAILED and (MODELS_DIR / _MODEL_NAME).exists()


def _detector():
    global _DETECTOR, _LOAD_FAILED
    if _DETECTOR is not None:
        return _DETECTOR
    if _LOAD_FAILED:
        return None
    path = MODELS_DIR / _MODEL_NAME
    if not path.exists() or not hasattr(cv2, "FaceDetectorYN"):
        _LOAD_FAILED = True
        return None
    try:
        _DETECTOR = cv2.FaceDetectorYN.create(
            str(path), "", (320, 320), score_threshold=0.55,
            nms_threshold=0.30, top_k=5000,
        )
    except Exception:
        _LOAD_FAILED = True
        _DETECTOR = None
    return _DETECTOR


def _enhance(image: np.ndarray) -> np.ndarray:
    """CLAHE + gentle unsharp mask; helps soft 360p/480p classroom faces."""
    try:
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        l_ch = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l_ch)
        out = cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
        blur = cv2.GaussianBlur(out, (0, 0), 1.1)
        return cv2.addWeighted(out, 1.45, blur, -0.45, 0)
    except Exception:
        return image


def _upscaled(image: np.ndarray) -> np.ndarray:
    h, w = image.shape[:2]
    target_w = 1280 if w < 960 else (1600 if w > 1600 else w)
    if target_w == w:
        return image
    if target_w > w:
        return cv2.resize(image, (target_w, max(2, int(round(h * target_w / w)))), interpolation=cv2.INTER_CUBIC)
    return cv2.resize(image, (target_w, max(2, int(round(h * target_w / w)))), interpolation=cv2.INTER_AREA)


def _run(det, image: np.ndarray) -> list[tuple[float, float, float, float, float]]:
    h, w = image.shape[:2]
    try:
        det.setInputSize((int(w), int(h)))
        _ok, faces = det.detect(image)
    except Exception:
        return []
    if faces is None:
        return []
    out = []
    for face in faces:
        try:
            x, y, bw, bh = (float(v) for v in face[:4])
            score = float(face[-1])
        except Exception:
            continue
        if bw <= 0 or bh <= 0:
            continue
        out.append((x, y, x + bw, y + bh, score))
    return out


def _nms(boxes: list[tuple[float, float, float, float, float]], iou_threshold: float = 0.35):
    ordered = sorted(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    kept: list[tuple[float, float, float, float, float]] = []
    for box in ordered:
        ok = True
        for prev in kept:
            ix1, iy1 = max(box[0], prev[0]), max(box[1], prev[1])
            ix2, iy2 = min(box[2], prev[2]), min(box[3], prev[3])
            inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
            if inter <= 0:
                continue
            area_a = max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])
            area_b = max(0.0, prev[2] - prev[0]) * max(0.0, prev[3] - prev[1])
            denom = area_a + area_b - inter
            if denom > 0 and inter / denom >= iou_threshold:
                ok = False
                break
        if ok:
            kept.append(box)
    return kept


def detect_faces(frame: np.ndarray) -> list[dict]:
    """Return normalized boxes for visible faces.

    Runs YuNet on the frame and its enhanced upscaled copy.  This is detection
    only: no face embedding or identity matching is performed.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return []
    det = _detector()
    if det is None:
        return []
    h, w = frame.shape[:2]
    work = _upscaled(frame)
    found: list[tuple[float, float, float, float, float]] = []
    for variant in (work, _enhance(work)):
        vh, vw = variant.shape[:2]
        sx, sy = w / max(1, vw), h / max(1, vh)
        for x1, y1, x2, y2, score in _run(det, variant):
            found.append((x1 * sx, y1 * sy, x2 * sx, y2 * sy, score))
    found = _nms(found, 0.35)
    # Low-confidence boxes on blurred 360p frames are often hair/shoulders.
    found = [b for b in found if b[4] >= 0.55]
    # Reject implausible aspect ratios and tiny noise boxes.
    found = [b for b in found if 0.55 <= (b[2] - b[0]) / max(1.0, b[3] - b[1]) <= 1.9]
    found = [b for b in found if (b[2] - b[0]) / max(1.0, w) >= 0.012 and (b[3] - b[1]) / max(1.0, h) >= 0.012]
    if len(found) >= 4:
        heights = sorted((b[3] - b[1]) for b in found)
        med = median(heights)
        if med > 0:
            # Foreground students can be 4-5x taller than the smallest back-row
            # faces in a 28-seat room; the old 2.6x cap dropped the obvious
            # front-row speakers, which also made calibration frame-dependent.
            found = [b for b in found if b[3] - b[1] <= med * 6.0 and b[3] - b[1] >= med * 0.23]
    found = sorted(found, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)[:80]
    out = []
    for x1, y1, x2, y2, score in sorted(found, key=lambda b: (b[1], b[0])):
        out.append({
            "x1": round(x1 / w, 4), "y1": round(y1 / h, 4),
            "x2": round(x2 / w, 4), "y2": round(y2 / h, 4),
            "cx": round((x1 + x2) / 2 / w, 4), "cy": round((y1 + y2) / 2 / h, 4),
            "w": round((x2 - x1) / w, 4), "h": round((y2 - y1) / h, 4),
            "score": round(float(score), 3),
        })
    return out
