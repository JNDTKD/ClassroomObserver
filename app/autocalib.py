"""Suggest seat boxes automatically from one preview frame.

This is deliberately a *suggestion* feature: OpenCV Haar face detection finds
visible frontal faces, expands each face into a head+desk seat box, and groups
faces into rows/columns. Side/back faces, occluded/empty seats and small rear
faces can be missed; the teacher reviews the boxes before saving.

No identity recognition is involved (same privacy model as the rest of the app).
"""
from __future__ import annotations

from statistics import median

import cv2
import numpy as np

from .face_detect import available as yunet_available
from .face_detect import detect_faces as yunet_detect_faces
from .object_detect import available as seat_model_available
from .object_detect import detect_objects, detect_objects_tiled

_CASCADE_FILES = (
    "haarcascade_frontalface_default.xml",
    "haarcascade_frontalface_alt2.xml",
)
_CASCADE_CACHE: dict[str, "cv2.CascadeClassifier | None"] = {}


def _cascade(name: str):
    if name in _CASCADE_CACHE:
        return _CASCADE_CACHE[name]
    path = ""
    try:
        path = cv2.data.haarcascades + name
    except Exception:
        path = ""
    clf = None
    if path:
        try:
            clf = cv2.CascadeClassifier(path)
            if clf.empty():
                clf = None
        except Exception:
            clf = None
    _CASCADE_CACHE[name] = clf
    return clf


def _iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    denom = area_a + area_b - inter
    return inter / denom if denom > 0 else 0.0


def _nms(boxes: list[tuple[float, float, float, float]], iou_threshold: float = 0.35) -> list[tuple[float, float, float, float]]:
    ordered = sorted(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    kept: list[tuple[float, float, float, float]] = []
    for box in ordered:
        if all(_iou(box, prev) < iou_threshold for prev in kept):
            kept.append(box)
    return kept


def detect_face_boxes(frame: np.ndarray) -> list[dict]:
    """Detect visible faces.

    Prefers YuNet (better on small/blurred faces); falls back to the original
    Haar cascade if the model/runtime is unavailable or finds nothing.  This is
    detection only: no face identity or embedding is stored.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return []
    if yunet_available():
        try:
            found = yunet_detect_faces(frame)
            if found:
                return found
        except Exception:
            pass
    return _detect_haar_boxes(frame)


def _detect_haar_boxes(frame: np.ndarray) -> list[dict]:
    """Original Haar fallback (visible frontal faces only)."""
    if frame is None or getattr(frame, "size", 0) == 0:
        return []
    h, w = frame.shape[:2]
    try:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # EqualizeHist helps dark rooms but hurt a bright/right-side face in the
        # sample; combine plain gray and CLAHE instead.
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    except Exception:
        return []
    min_side = max(18, int(h * 0.022))
    found: list[tuple[float, float, float, float]] = []
    for name in _CASCADE_FILES:
        clf = _cascade(name)
        if clf is None:
            continue
        for base_img in (gray, clahe):
            for factor in (1.0, 1.5):
                if factor == 1.0:
                    work = base_img
                else:
                    work = cv2.resize(base_img, None, fx=factor, fy=factor, interpolation=cv2.INTER_LINEAR)
                try:
                    dets = clf.detectMultiScale(
                        work, scaleFactor=1.07, minNeighbors=5,
                        minSize=(max(12, int(min_side * factor)), max(12, int(min_side * factor))),
                    )
                except Exception:
                    dets = []
                for (x, y, bw, bh) in dets:
                    x, y, bw, bh = x / factor, y / factor, bw / factor, bh / factor
                    if bw <= 0 or bh <= 0:
                        continue
                    # Drop implausible face aspect ratios.
                    if not (0.55 <= bw / bh <= 1.9):
                        continue
                    found.append((x, y, x + bw, y + bh))
    found = _nms(found, 0.35)
    # Reject implausibly large "faces" (posters / close-up false positives): on
    # a classroom frame faces should be roughly comparable in scale.  Use the
    # median only when we have enough detections to estimate it.
    heights = sorted((b[3] - b[1]) / h for b in found)
    if len(heights) >= 4:
        med = median(heights)
        if med > 0:
            found = [b for b in found if (b[3] - b[1]) / h <= med * 2.4 and (b[3] - b[1]) / h >= med * 0.25]
    # Keep the largest detections if a busy scene produced suspiciously many.
    found.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    found = found[:60]
    boxes = []
    for (x1, y1, x2, y2) in found:
        boxes.append({
            "x1": round(x1 / w, 4), "y1": round(y1 / h, 4),
            "x2": round(x2 / w, 4), "y2": round(y2 / h, 4),
            "cx": round((x1 + x2) / 2 / w, 4), "cy": round((y1 + y2) / 2 / h, 4),
            "w": round((x2 - x1) / w, 4), "h": round((y2 - y1) / h, 4),
        })
    return boxes


def seats_from_face_boxes(face_boxes: list[dict], width: int, height: int) -> tuple[list[dict], dict]:
    """Turn normalized face boxes into row/column seat suggestions.

    Row 1 is the front/bottom row (same convention as manual calibration).
    """
    if not face_boxes:
        return [], {"rows": 0, "cols": 0, "face_count": 0}
    items = []
    for fb in face_boxes:
        try:
            x1, y1, x2, y2 = (float(fb[k]) for k in ("x1", "y1", "x2", "y2"))
        except (KeyError, TypeError, ValueError):
            continue
        fw, fh = x2 - x1, y2 - y1
        if fw <= 0.004 or fh <= 0.004:
            continue
        items.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2,
                      "w": fw, "h": fh})
    if not items:
        return [], {"rows": 0, "cols": 0, "face_count": 0}

    # Row clustering by face-centre y.  Front rows are usually larger (lower
    # in the image), so use the median face height rather than a fixed value.
    items.sort(key=lambda it: it["cy"])
    med_h = median([it["h"] for it in items]) or 0.05
    row_tol = max(0.055, med_h * 0.85)
    groups: list[list[dict]] = []
    for it in items:
        if groups:
            mean_y = sum(x["cy"] for x in groups[-1]) / len(groups[-1])
            if abs(it["cy"] - mean_y) <= row_tol:
                groups[-1].append(it)
                continue
        groups.append([it])

    # Top group = highest row number; bottom group = seat row 1.
    rows: list[dict] = []
    nrows = len(groups)
    for gi, group in enumerate(groups):
        group.sort(key=lambda it: it["cx"])
        row_num = nrows - gi
        cols: list[dict] = []
        for ci, it in enumerate(group):
            fw, fh = it["w"], it["h"]
            cx = it["cx"]
            seat_w = min(0.60, max(0.045, fw * 2.2))
            sx1 = max(0.004, min(0.996 - seat_w, cx - seat_w / 2))
            sx2 = min(0.996, sx1 + seat_w)
            sy1 = max(0.004, it["y1"] - fh * 0.55)
            sy2 = min(0.996, it["y2"] + fh * 2.4)
            if sy2 - sy1 < 0.07:
                sy2 = min(0.996, sy1 + 0.10)
            cols.append({
                "id": f"R{row_num}S{ci + 1}",
                "label": f"{row_num}排{ci + 1}座",
                "row": row_num, "col": ci + 1,
                "x1": round(sx1, 4), "y1": round(sy1, 4),
                "x2": round(sx2, 4), "y2": round(sy2, 4),
            })
        rows.append({"row": row_num, "items": cols})
    rows.sort(key=lambda r: r["row"], reverse=True)
    seats = [seat for row in rows for seat in row["items"]]
    return seats, {"rows": nrows, "cols": max((len(r["items"]) for r in rows), default=0),
                   "face_count": len(face_boxes)}


def auto_seats(frame: np.ndarray) -> tuple[list[dict], dict]:
    """Detect faces and return (seats, metadata)."""
    h, w = frame.shape[:2]
    faces = detect_face_boxes(frame)
    seats, grid = seats_from_face_boxes(faces, w, h)
    meta = {
        "face_count": len(faces),
        "rows": grid["rows"],
        "cols": grid["cols"],
        "method": "yunet-face" if yunet_available() else "opencv-haar",
        "model": "yunet+face" if yunet_available() else "haar",
        "note": ("自动标定根据当前画面的可见正脸推测座位（低清晰度/模糊人脸已自动放大增强）；"
                 "空座、侧脸/低头/遮挡、后排小脸可能漏检，也可能把海报/照片中的人脸算进来。"
                 "请检查座位框后再保存，必要时手动标定。"),
    }
    return seats, meta


# ---------------------------------------------------------------------------
# Seat recognition (people + chairs + faces)
# ---------------------------------------------------------------------------

def _clip(x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, float]:
    x1, x2 = sorted((max(0.004, min(0.996, float(x1))), max(0.004, min(0.996, float(x2)))))
    y1, y2 = sorted((max(0.004, min(0.996, float(y1))), max(0.004, min(0.996, float(y2)))))
    return x1, y1, x2, y2


def _face_seat(fb: dict) -> dict | None:
    try:
        x1, y1, x2, y2 = (float(fb[k]) for k in ("x1", "y1", "x2", "y2"))
    except (KeyError, TypeError, ValueError):
        return None
    fw, fh = x2 - x1, y2 - y1
    if fw <= 0.004 or fh <= 0.004:
        return None
    cx = (x1 + x2) / 2
    # YuNet boxes are tighter than Haar's (they exclude hair), so widen a bit
    # more to cover the head/shoulders; still well under a desk width.
    sw = min(0.60, max(0.12, fw * 3.0))
    sx1 = max(0.004, min(0.996 - sw, cx - sw / 2))
    sy1 = max(0.004, y1 - fh * 0.55)
    sy2 = min(0.996, y2 + fh * 2.4)
    if sy2 - sy1 < 0.07:
        sy2 = min(0.996, sy1 + 0.10)
    x1, y1, x2, y2 = _clip(sx1, sy1, sx1 + sw, sy2)
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "anchor_h": fh,
            "head_cy": (y1 + y2) / 2.0, "source": "face"}


def _person_seat(obj: dict) -> dict | None:
    x1, y1, x2, y2 = (float(obj[k]) for k in ("x1", "y1", "x2", "y2"))
    pw, ph = x2 - x1, y2 - y1
    if pw < 0.025 or ph < 0.05:
        return None
    # A box this wide is usually a "group of people" detection, not one seat.
    if pw > 0.24:
        return None
    pad = max(0.012, pw * 0.06)
    sx1, sy1, sx2, _unused = _clip(x1 - pad, y1, x2 + pad, y2)
    # A person box usually ends at the hands/waist; extend a bit to include the desk.
    ey1 = max(0.004, y1 - ph * 0.02)
    ey2 = min(0.996, max(y1 + 0.16, y1 + ph * 0.88) + 0.10)
    x1, y1, x2, y2 = _clip(sx1, ey1, sx2, ey2)
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "anchor_h": ph,
            "head_cy": min(0.99, y1 + ph * 0.18), "source": "person"}


def _chair_seat(obj: dict) -> dict | None:
    x1, y1, x2, y2 = (float(obj[k]) for k in ("x1", "y1", "x2", "y2"))
    cw, ch = x2 - x1, y2 - y1
    if cw < 0.02 or ch < 0.03 or cw > 0.18:
        return None
    cx = (x1 + x2) / 2
    sw = max(0.10, min(0.22, cw * 1.8))
    sx1 = max(0.004, min(0.996 - sw, cx - sw / 2))
    sy1 = max(0.004, y1 - ch * 0.35)
    sy2 = min(0.996, y1 + max(0.10, ch * 0.68))
    x1, y1, x2, y2 = _clip(sx1, sy1, sx1 + sw, sy2)
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "anchor_h": ch,
            "head_cy": y1, "source": "chair"}


def _box_iou(a: dict, b: dict) -> float:
    ix1, iy1 = max(a["x1"], b["x1"]), max(a["y1"], b["y1"])
    ix2, iy2 = min(a["x2"], b["x2"]), min(a["y2"], b["y2"])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    area_a = max(0.0, a["x2"] - a["x1"]) * max(0.0, a["y2"] - a["y1"])
    area_b = max(0.0, b["x2"] - b["x1"]) * max(0.0, b["y2"] - b["y1"])
    denom = area_a + area_b - inter
    return inter / denom if denom > 0 else 0.0


def _center_inside(outer: dict, inner: dict) -> bool:
    cx, cy = (inner["x1"] + inner["x2"]) / 2, (inner["y1"] + inner["y2"]) / 2
    return outer["x1"] <= cx <= outer["x2"] and outer["y1"] <= cy <= outer["y2"]


def _add_candidate(out: list[dict], cand: dict | None) -> None:
    if not cand:
        return
    for prev in out:
        if _box_iou(prev, cand) >= 0.28 or _center_inside(prev, cand) or _center_inside(cand, prev):
            return
    out.append(cand)


def _group_seat_boxes(cands: list[dict]) -> tuple[list[dict], dict]:
    items = []
    for c in cands:
        x1, y1, x2, y2 = (float(c[k]) for k in ("x1", "y1", "x2", "y2"))
        if x2 - x1 < 0.025 or y2 - y1 < 0.045 or x2 - x1 > 0.26:
            continue
        items.append({**c, "cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2,
                      "row_y": float(c.get("head_cy", (y1 + y2) / 2))})
    if not items:
        return [], {"rows": 0, "cols": 0}
    items.sort(key=lambda it: it["row_y"])
    anchors = [max(0.02, float(it.get("anchor_h", 0.1))) for it in items]
    med_anchor = median(anchors)
    # Cluster by the *head/face* vertical position, not the bottom of the seat
    # box: tall foreground seats have shifted centres and previously merged
    # back rows / split front-row pairs. Keep tolerance tied to head height.
    row_tol = max(0.032, min(0.055, med_anchor * 0.5))
    groups: list[list[dict]] = []
    for it in items:
        if groups:
            mean_y = sum(x["row_y"] for x in groups[-1]) / len(groups[-1])
            if abs(it["row_y"] - mean_y) <= row_tol:
                groups[-1].append(it)
                continue
        groups.append([it])
    rows = []
    nrows = len(groups)
    for gi, group in enumerate(groups):
        group.sort(key=lambda it: it["cx"])
        row_num = nrows - gi
        cols = []
        for ci, it in enumerate(group):
            cols.append({
                "id": f"R{row_num}S{ci + 1}",
                "label": f"{row_num}排{ci + 1}座",
                "row": row_num, "col": ci + 1,
                "x1": round(it["x1"], 4), "y1": round(it["y1"], 4),
                "x2": round(it["x2"], 4), "y2": round(it["y2"], 4),
            })
        rows.append({"row": row_num, "items": cols})
    rows.sort(key=lambda r: r["row"], reverse=True)
    seats = [seat for row in rows for seat in row["items"]]
    return seats, {"rows": nrows, "cols": max((len(r["items"]) for r in rows), default=0)}


def recognize_seats(frame: np.ndarray) -> tuple[list[dict], dict]:
    """Recognize seat candidates from faces, people and chairs.

    Broader than face-only calibration: YOLOX suggests people whose faces are
    blurred/turned away and candidate empty chairs; YuNet face seats take
    priority for occupied seats.  All results are reviewable candidates.  The
    models are detection-only - no identity recognition, no face embeddings.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return [], {"face_count": 0, "rows": 0, "cols": 0, "person_count": 0,
                    "chair_count": 0, "empty_count": 0, "method": "",
                    "seat_model": False, "note": "无可用画面"}
    faces = detect_face_boxes(frame)
    objects = []
    if seat_model_available():
        try:
            # Tiled inference recovers the many 20-45 px seated students that
            # whole-frame 416 px YOLOX misses.  Keep whole-frame detections as
            # a fallback if tiled inference fails.
            objects = detect_objects_tiled(frame)
            if not objects:
                objects = detect_objects(frame)
        except Exception:
            try:
                objects = detect_objects(frame)
            except Exception:
                objects = []
    persons = [o for o in objects if o.get("label") == "person"]
    chairs = [o for o in objects if o.get("label") == "chair"]
    candidates: list[dict] = []
    face_boxes = []
    # Faces are precise for occupied seats and each face is a distinct person.
    # Do NOT run them through _add_candidate(): in a dense classroom the
    # expanded seat boxes overlap the row in front/behind and would otherwise
    # silently merge away real students (in testing 27 faces collapsed to 15).
    for fb in faces:
        seat = _face_seat(fb)
        if seat:
            candidates.append(seat)
            face_boxes.append(fb)
    # Estimate the number of people with tiled YOLOX and only add the number
    # of person candidates that faces did not account for.  Adding every
    # unmatched person box over-counts (foreground pairs create group/partial
    # boxes); the count difference is much more stable on dense classes.
    need_people = max(0, len(persons) - len(faces))
    unmatched = []
    for person in persons:
        matched = False
        for fb in face_boxes:
            cx = fb.get("cx", (fb["x1"] + fb["x2"]) / 2)
            cy = fb.get("cy", (fb["y1"] + fb["y2"]) / 2)
            if person["x1"] - 0.05 <= cx <= person["x2"] + 0.05 and person["y1"] - 0.07 <= cy <= person["y2"] + 0.07:
                matched = True
                break
        if not matched:
            unmatched.append(person)
    unmatched.sort(key=lambda p: float(p.get("score", 0.0)), reverse=True)
    added = 0
    for person in unmatched:
        if added >= need_people:
            break
        seat = _person_seat(person)
        # In dense rows a missing person's tall seat box can overlap the face
        # seat of a student in the row behind without being the same person.
        # Only reject near-duplicates; count matching already limits how many
        # people we add.
        if seat and not any(_box_iou(seat, c) >= 0.75 for c in candidates):
            candidates.append(seat)
            added += 1
    empty_count = 0
    for chair in chairs:
        cx = (chair["x1"] + chair["x2"]) / 2
        cy = (chair["y1"] + chair["y2"]) / 2
        occupied = False
        for person in persons:
            if person["x1"] - 0.02 <= cx <= person["x2"] + 0.02 and person["y1"] <= cy <= person["y2"]:
                occupied = True
                break
            if _box_iou(chair, person) >= 0.18:
                occupied = True
                break
        if occupied:
            continue
        seat = _chair_seat(chair)
        if not seat:
            continue
        if any(_box_iou(seat, c) >= 0.18 or _center_inside(seat, c) or _center_inside(c, seat) for c in candidates):
            continue
        candidates.append(seat)
        empty_count += 1
    seats, grid = _group_seat_boxes(candidates)
    meta = {
        "face_count": len(faces),
        "person_count": len(persons),
        "chair_count": len(chairs),
        "empty_count": empty_count,
        "rows": grid["rows"],
        "cols": grid["cols"],
        "method": "yunet+yolox-tiled" if objects else ("yunet-face" if yunet_available() else "opencv-haar"),
        "seat_model": bool(objects),
        "note": ("座位识别综合当前画面的正脸、人物和椅子位置推测座位（包含疑似空座）；"
                 "低清晰度/模糊人脸会尝试放大、对比度增强与 YuNet 检测。结果只是候选，"
                 "教师需检查、右键移除误检（如老师站位、杂物/椅子）后再保存。"),
    }
    return seats, meta
