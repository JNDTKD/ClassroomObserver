"""Small COCO object detector used only for *seat* suggestions.

YOLOX-nano (Megvii, Apache-2.0; inference code adapted from OpenCV Zoo's
YOLOX demo, also Apache-2.0) finds people, chairs and tables.  It is used to
suggest seats for people whose faces are blurred/turned away, and candidate
seats for empty chairs.  It is NOT a face recognizer and produces no identity
information.

The ~3.5 MB model lives in the Media-Pack for the two-file edition, so a
core-only install simply falls back to face-only seat suggestions.  The
single-file edition includes it.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .config import MODELS_DIR

MODEL_NAME = "yolox_nano.onnx"
CLASSES = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
    "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat",
    "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack",
    "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
    "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
    "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink", "refrigerator",
    "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush",
)
_WANTED = {"person", "chair", "bench", "couch", "dining table"}
_DETECTOR = None
_LOAD_FAILED = False


def available() -> bool:
    return not _LOAD_FAILED and (MODELS_DIR / MODEL_NAME).exists()


def _nms(boxes: list[list[float]], scores: list[float], iou_threshold: float = 0.45) -> list[int]:
    try:
        keep = cv2.dnn.NMSBoxes(boxes, scores, 0.0, iou_threshold)
        return [int(i) for i in np.asarray(keep).reshape(-1)] if len(keep) else []
    except Exception:
        order = sorted(range(len(boxes)), key=lambda i: scores[i], reverse=True)
        kept: list[int] = []
        for i in order:
            ax, ay, aw, ah = boxes[i]
            good = True
            for j in kept:
                bx, by, bw, bh = boxes[j]
                ix1, iy1 = max(ax, bx), max(ay, by)
                ix2, iy2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
                inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                denom = aw * ah + bw * bh - inter
                if denom > 0 and inter / denom >= iou_threshold:
                    good = False
                    break
            if good:
                kept.append(i)
        return kept


def _load():
    global _DETECTOR, _LOAD_FAILED
    if _DETECTOR is not None:
        return _DETECTOR
    if _LOAD_FAILED:
        return None
    path = MODELS_DIR / MODEL_NAME
    if not path.exists():
        _LOAD_FAILED = True
        return None
    try:
        net = cv2.dnn.readNet(str(path))
        net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    except Exception:
        _LOAD_FAILED = True
        return None
    _DETECTOR = _YoloXNet(net)
    return _DETECTOR


class _YoloXNet:
    def __init__(self, net, input_size: int = 416):
        self.net = net
        self.input_size = int(input_size)
        self.strides = [8, 16, 32]
        self.grids = []
        self.expanded_strides = []
        for stride in self.strides:
            hsize = self.input_size // stride
            wsize = self.input_size // stride
            xv, yv = np.meshgrid(np.arange(wsize), np.arange(hsize))
            grid = np.stack((xv, yv), 2).reshape(1, -1, 2)
            self.grids.append(grid)
            self.expanded_strides.append(np.full((*grid.shape[:2], 1), stride))
        self.grids = np.concatenate(self.grids, 1)
        self.expanded_strides = np.concatenate(self.expanded_strides, 1)

    def detect(self, image: np.ndarray, score_threshold: float = 0.25) -> list[tuple[float, float, float, float, float, int]]:
        h, w = image.shape[:2]
        size = self.input_size
        ratio = min(size / max(1, h), size / max(1, w))
        resized = cv2.resize(image, (max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))),
                             interpolation=cv2.INTER_LINEAR)
        padded = np.full((size, size, 3), 114, dtype=np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
        blob = np.transpose(rgb, (2, 0, 1))[None].astype(np.float32)
        self.net.setInput(blob)
        output = self.net.forward(self.net.getUnconnectedOutLayersNames())[0]
        dets = output[0].copy()
        dets[:, :2] = (dets[:, :2] + self.grids) * self.expanded_strides
        dets[:, 2:4] = np.exp(dets[:, 2:4]) * self.expanded_strides
        boxes = dets[:, :4]
        xywh = np.ones_like(boxes)
        xywh[:, 0] = boxes[:, 0] - boxes[:, 2] / 2.0
        xywh[:, 1] = boxes[:, 1] - boxes[:, 3] / 2.0
        xywh[:, 2] = boxes[:, 2]
        xywh[:, 3] = boxes[:, 3]
        scores = dets[:, 4:5] * dets[:, 5:]
        max_scores = np.max(scores, axis=1)
        class_ids = np.argmax(scores, axis=1).astype(int)
        wanted = [i for i in range(len(xywh)) if max_scores[i] >= score_threshold]
        if not wanted:
            return []
        kept = []
        for i in wanted:
            name = CLASSES[class_ids[i]] if class_ids[i] < len(CLASSES) else ""
            if name in _WANTED:
                kept.append(i)
        if not kept:
            return []
        nms = _nms([xywh[i].tolist() for i in kept], [float(max_scores[i]) for i in kept])
        out = []
        for k in nms:
            i = kept[k]
            x, y, bw, bh = (xywh[i] / ratio)
            out.append((float(x) / w, float(y) / h, float(x + bw) / w, float(y + bh) / h,
                        float(max_scores[i]), int(class_ids[i])))
        return out


def _object_dict(x1: float, y1: float, x2: float, y2: float, score: float, class_id: int) -> dict:
    name = CLASSES[class_id] if class_id < len(CLASSES) else "object"
    return {
        "label": name, "score": round(float(score), 3),
        "x1": round(max(0.0, min(1.0, x1)), 4),
        "y1": round(max(0.0, min(1.0, y1)), 4),
        "x2": round(max(0.0, min(1.0, x2)), 4),
        "y2": round(max(0.0, min(1.0, y2)), 4),
    }


def detect_objects(frame: np.ndarray) -> list[dict]:
    """Return normalized person/chair/table detections."""
    if frame is None or getattr(frame, "size", 0) == 0:
        return []
    det = _load()
    if det is None:
        return []
    try:
        raw = det.detect(frame)
    except Exception:
        return []
    return [_object_dict(x1, y1, x2, y2, score, cid) for x1, y1, x2, y2, score, cid in raw]


def detect_objects_tiled(frame: np.ndarray, score_threshold: float = 0.2) -> list[dict]:
    """Detect people/chairs on the full frame plus four overlapping tiles.

    A 720p/1080p classroom has many 20-45 px seated people that YOLOX misses
    when the whole frame is squeezed into 416 px.  Two-by-two overlapping tiles
    recover them; duplicates are removed by score/centre/IoU clustering.
    Used only for *seat candidates* (no identity information).
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return []
    det = _load()
    if det is None:
        return []
    h, w = frame.shape[:2]
    if w < 900 or h < 500:
        # Small images lose nothing from whole-frame inference.
        tiles = [(0, 0, frame)]
    else:
        tile_w = min(w, max(800, min(1280, int(w * 0.625))))
        tile_h = min(h, max(480, min(960, int(h * 0.667))))
        xs = sorted({0, max(0, w - tile_w)})
        ys = sorted({0, max(0, h - tile_h)})
        tiles = [(0, 0, frame)]
        for x0 in xs:
            for y0 in ys:
                tiles.append((x0, y0, frame[y0:y0 + tile_h, x0:x0 + tile_w]))
    found: dict[int, list[dict]] = {i: [] for i in range(len(CLASSES))}
    for x0, y0, tile in tiles:
        th, tw = tile.shape[:2]
        if th <= 0 or tw <= 0:
            continue
        try:
            raw = det.detect(tile, score_threshold)
        except Exception:
            continue
        for x1, y1, x2, y2, score, class_id in raw:
            if class_id >= len(CLASSES):
                continue
            gx1 = (x0 + x1 * tw) / w
            gy1 = (y0 + y1 * th) / h
            gx2 = (x0 + x2 * tw) / w
            gy2 = (y0 + y2 * th) / h
            found[class_id].append(_object_dict(gx1, gy1, gx2, gy2, score, class_id))
    out: list[dict] = []
    for class_id, items in found.items():
        # Keep the strongest box of a cluster. People can overlap heavily in a
        # tiled view; chairs not so much.
        items.sort(key=lambda d: d["score"], reverse=True)
        keep: list[dict] = []
        for item in items:
            cx = (item["x1"] + item["x2"]) / 2.0
            cy = (item["y1"] + item["y2"]) / 2.0
            dup = False
            for prev in keep:
                px = (prev["x1"] + prev["x2"]) / 2.0
                py = (prev["y1"] + prev["y2"]) / 2.0
                inter_x = max(0.0, min(item["x2"], prev["x2"]) - max(item["x1"], prev["x1"]))
                inter_y = max(0.0, min(item["y2"], prev["y2"]) - max(item["y1"], prev["y1"]))
                inter = inter_x * inter_y
                aa = max(1e-6, (item["x2"] - item["x1"]) * (item["y2"] - item["y1"]))
                bb = max(1e-6, (prev["x2"] - prev["x1"]) * (prev["y2"] - prev["y1"]))
                iou = inter / max(1e-6, aa + bb - inter)
                dist_x, dist_y = 0.035, 0.05
                if iou >= 0.30 or (abs(cx - px) < dist_x and abs(cy - py) < dist_y):
                    dup = True
                    break
            if not dup:
                keep.append(item)
        out.extend(keep)
    return out
