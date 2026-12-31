from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .util import fmt_clock

_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


@lru_cache(maxsize=32)
def _font(size: int, bold: bool = False):
    candidates = list(_FONT_CANDIDATES)
    if bold:
        candidates = [c for c in candidates if "bd" in c] + candidates
    for candidate in candidates:
        try:
            if Path(candidate).exists():
                return ImageFont.truetype(candidate, size=size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def _fit_box(box: tuple[float, float, float, float], w: int, h: int):
    x1, y1, x2, y2 = box
    return (int(round(x1 * w)), int(round(y1 * h)), int(round(x2 * w)), int(round(y2 * h)))


def _draw_label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font, fill=(255, 255, 255),
                bg=(26, 36, 52), pad: int = 6, anchor: str = "lt"):
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    except Exception:
        tw, th = len(text) * 10, 16
    x, y = xy
    # Keep labels inside the frame.
    x = max(2, min(x, 10000))
    draw.rounded_rectangle((x - pad, y - pad, x + tw + pad, y + th + pad + 2), radius=pad, fill=bg)
    draw.text((x, y - 1), text, font=font, fill=fill)


def _to_pil(frame: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))


def _to_bgr(image: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)


def pixelate_frame(frame: np.ndarray, boxes: list[tuple[float, float, float, float]],
                   strength: int = 18) -> np.ndarray:
    """Pixelate the supplied normalised face/head boxes, in place on a copy."""
    out = frame.copy()
    h, w = out.shape[:2]
    for box in boxes:
        x1, y1, x2, y2 = _fit_box(box, w, h)
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        if x2 - x1 < 8 or y2 - y1 < 8:
            continue
        region = out[y1:y2, x1:x2]
        sw = max(2, (x2 - x1) // strength)
        sh = max(2, (y2 - y1) // strength)
        small = cv2.resize(region, (sw, sh), interpolation=cv2.INTER_AREA)
        # Mild blur inside each mosaic cell keeps the face unrecognisable while
        # keeping the evidence readable as "a student was turned toward ...".
        small = cv2.GaussianBlur(small, (3, 3), 0)
        out[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
    return out


def face_boxes_for_frame(seats: list[dict], observations: dict, prefer_face: bool = True) -> list[tuple[float, float, float, float]]:
    """Approximate every student's face region from current observations.

    Used only for on-device evidence pixelation. If a face/head box is not
    available, the upper part of the calibrated seat box is pixelated instead.
    """
    boxes: list[tuple[float, float, float, float]] = []
    for seat in seats:
        obs = observations.get(seat["id"])
        box = None
        if obs is not None:
            box = (getattr(obs, "face_box", None) if prefer_face else None) or getattr(obs, "head_box", None)
        if box is None:
            sx1, sy1, sx2, sy2 = seat["x1"], seat["y1"], seat["x2"], seat["y2"]
            sw, sh = sx2 - sx1, sy2 - sy1
            box = (sx1 + 0.18 * sw, max(0.0, sy1 - 0.02 * sh), sx2 - 0.18 * sw, sy1 + 0.38 * sh)
        x1, y1, x2, y2 = box
        # Expand a little so hair/ears are covered too.
        bw, bh = x2 - x1, y2 - y1
        boxes.append((max(0.0, x1 - 0.12 * bw), max(0.0, y1 - 0.12 * bh),
                      min(1.0, x2 + 0.12 * bw), min(1.0, y2 + 0.12 * bh)))
    return boxes


def draw_live_overlay(frame: np.ndarray, seats: list[dict], observations: dict,
                      active_seats: list[str] | set[str], audio_state: dict,
                      source_label: str, running: bool = True,
                      evidence_now: float | None = None,
                      evidence_face_blurred: bool = True) -> np.ndarray:
    """Draw seat boxes + a compact status strip onto a BGR frame."""
    h, w = frame.shape[:2]
    image = _to_pil(frame)
    draw = ImageDraw.Draw(image)
    s = max(1.0, w / 1280.0)
    f_seat = _font(max(13, int(15 * s)))
    f_small = _font(max(11, int(12 * s)))
    f_head = _font(max(15, int(18 * s)), bold=True)

    active = set(active_seats or [])
    for seat in seats:
        x1, y1, x2, y2 = _fit_box((seat["x1"], seat["y1"], seat["x2"], seat["y2"]), w, h)
        obs = observations.get(seat["id"])
        present = bool(obs and obs.present)
        is_active = seat["id"] in active
        if is_active:
            color = (232, 80, 52)
            width = max(3, int(4 * s))
        elif present:
            color = (88, 166, 255)
            width = max(2, int(3 * s))
        else:
            color = (150, 162, 176)
            width = max(1, int(2 * s))
        draw.rounded_rectangle((x1, y1, x2, y2), radius=max(6, int(9 * s)), outline=color, width=width)
        label = seat.get("label", seat["id"])
        if is_active:
            label = f"{label} · 疑似交谈"
        elif not present and running:
            label = f"{label} · 空"
        lx, ly = x1 + int(4 * s), max(int(4 * s), y1 - int(28 * s))
        _draw_label(draw, (lx, ly), label, f_seat, bg=(176, 48, 32) if is_active else (22, 34, 52))

    # Top strip: status + time + source.
    overlay = Image.new("RGBA", (w, int(54 * s)), (10, 18, 30, 180))
    image.paste(Image.alpha_composite(image.crop((0, 0, w, int(54 * s))).convert("RGBA"), overlay).convert("RGB"), (0, 0))
    draw = ImageDraw.Draw(image)
    dot = (72, 200, 120) if running else (160, 160, 160)
    draw.ellipse((int(18 * s), int(20 * s), int(30 * s), int(32 * s)), fill=dot)
    draw.text((int(38 * s), int(15 * s)), "课堂观察助手", font=f_head, fill=(255, 255, 255))
    draw.text((int(38 * s) + int(150 * s), int(20 * s)), "本地运行 · 座位级 · 不认脸", font=f_small, fill=(178, 198, 220))
    if audio_state:
        mode = audio_state.get("mode")
        if mode == "audio":
            audio_txt = "● 语音活动" if audio_state.get("speech") else "○ 环境声"
            audio_color = (255, 196, 92) if audio_state.get("speech") else (170, 190, 210)
        elif mode == "visual":
            audio_txt = "仅视觉（无音频）"
            audio_color = (255, 170, 120)
        else:
            audio_txt = "音频检测中…"
            audio_color = (170, 190, 210)
        tw = draw.textlength(audio_txt, font=f_small)
        draw.text((w - int(22 * s) - tw, int(18 * s)), audio_txt, font=f_small, fill=audio_color)
        stamp = fmt_clock(evidence_now or time.time())
        draw.text((w - int(32 * s) - tw, int(36 * s)), stamp, font=f_small, fill=(160, 180, 200))
    source_short = source_label if len(source_label) <= 26 else source_label[:25] + "…"
    draw.text((int(38 * s), int(38 * s)), source_short, font=f_small, fill=(160, 180, 200))

    # Event evidence watermark.
    if evidence_now is not None:
        text = ("事件快照 · 人脸已打码 · 仅供教师复核" if evidence_face_blurred
                else "事件快照 · 未打码 · 仅供教师复核")
        tw = draw.textlength(text, font=f_small)
        _draw_label(draw, (max(4, (w - int(tw)) // 2), h - int(38 * s)), text, f_small,
                    bg=(20, 28, 42), pad=max(4, int(6 * s)))
    return _to_bgr(image)
