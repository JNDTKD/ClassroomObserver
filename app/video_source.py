from __future__ import annotations

import os
import time
from pathlib import Path

import cv2
import numpy as np

from .config import masked_source, source_label, source_path, source_uri
from .util import mask_url


class SourceError(RuntimeError):
    pass


class VideoSource:
    """A small OpenCV frame source for RTSP cameras, uploaded videos and webcams."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.src = cfg["source"]
        self.kind = self.src["type"]
        self.uri = source_uri(cfg)
        self.cap: cv2.VideoCapture | None = None
        self.width = 0
        self.height = 0
        self.fps = 0.0
        self.error = ""
        self.connected = False
        self.ended = False
        self.frames_read = 0
        self._next_frame_at = 0.0
        self._last_frame_at = 0.0
        self.total_frames = 0
        self._play_start: float | None = None
        self._next_idx = 0
        self._last_idx = -1
        self._last_frame = None

    # ---------------------------------------------------------------- open
    def open(self) -> bool:
        self.close()
        self.error = ""
        if self.uri is None or (isinstance(self.uri, str) and not self.uri.strip()):
            self.error = "还没有配置视频源"
            return False
        if self.kind in ("file", "sample_real"):
            path = source_path(self.cfg)
            if path is None or not path.exists():
                self.error = "找不到视频文件，请重新上传" if self.kind == "file" else "找不到真实教室示例视频，请确认媒体包/安装完整"
                return False
        if self.kind == "rtsp":
            # Force TCP for reliability on school LANs and cap connection time
            # so an unreachable camera fails in seconds, not 30+ seconds.
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
            try:
                params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 6000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 6000]
                self.cap = cv2.VideoCapture(self.uri, cv2.CAP_FFMPEG, params)
            except Exception:
                try:
                    self.cap = cv2.VideoCapture(self.uri, cv2.CAP_FFMPEG)
                except Exception as exc:
                    self.error = f"无法打开 RTSP 视频源（{type(exc).__name__}）"
                    return False
        elif self.kind == "webcam":
            self.cap = cv2.VideoCapture(int(self.uri))
        else:
            self.cap = cv2.VideoCapture(str(self.uri))
        if self.cap is None or not self.cap.isOpened():
            self.error = self._friendly_error()
            self.close()
            return False
        try:
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        try:
            self.fps = float(self.cap.get(cv2.CAP_PROP_FPS) or 0.0)
        except Exception:
            self.fps = 0.0
        if self.fps <= 0 or self.fps > 120:
            self.fps = 25.0
        self.connected = True
        self.ended = False
        self.frames_read = 0
        self._next_frame_at = 0.0
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) if self.kind in ("file", "sample_real") else 0
        self._play_start = None
        self._next_idx = 0
        self._last_idx = -1
        self._last_frame = None
        return True

    def _friendly_error(self) -> str:
        if self.kind == "rtsp":
            return "无法连接 RTSP 摄像头，请检查地址、账号密码、网络和端口"
        if self.kind == "webcam":
            return "无法打开本机摄像头，请检查是否被其他软件占用"
        if self.kind == "file":
            return "无法读取视频文件，请确认格式为 MP4/MOV/AVI/MKV"
        return "视频源不可用"

    def close(self) -> None:
        self.connected = False
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    # ---------------------------------------------------------------- read
    def read(self) -> tuple[np.ndarray | None, float]:
        import numpy as np  # local import keeps module import light

        if not self.connected or self.cap is None:
            return None, time.time()
        if self.kind in ("file", "sample_real"):
            return self._read_file()
        ok, frame = self.cap.read()
        if not ok or frame is None:
            self.error = self._friendly_error()
            return None, time.time()
        self.frames_read += 1
        self._last_frame_at = time.time()
        return frame, self._last_frame_at

    def _read_file(self) -> tuple["np.ndarray | None", float]:
        """Play a recorded clip at its native speed, skipping frames to catch up.

        The analysis loop runs at only ~5 fps while the clip is 25–30 fps. Reading
        one source frame per analysis tick would make a 17 s clip take ~100 s.
        Instead, compute the wall-clock target frame and decode forward to it.
        """
        now = time.time()
        if not self.connected or self.cap is None:
            return None, now
        if self._play_start is None:
            self._play_start = time.monotonic()
            self._next_idx = 0
            self._last_idx = -1
            self._last_frame = None
            try:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            except Exception:
                pass
        speed = max(0.25, float(self.src.get("speed", 1.0) or 1.0))
        elapsed = max(0.0, time.monotonic() - self._play_start)
        fps = max(1.0, self.fps)
        loop = bool(self.src.get("loop"))
        if self.total_frames > 0:
            raw_target = int(elapsed * fps * speed)
            if loop:
                target = raw_target % self.total_frames
                if target < self._last_idx:
                    # Wrapped around: seek to the start.
                    try:
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    except Exception:
                        pass
                    self._next_idx = 0
                    self._last_idx = -1
                    self._last_frame = None
            else:
                if raw_target >= self.total_frames:
                    self.ended = True
                    self.connected = False
                    return None, now
                target = raw_target
            # Decode forward to the target; at most a handful of frames per tick.
            attempts = 0
            while self._next_idx <= target and attempts < 240:
                ok, frame = self.cap.read()
                attempts += 1
                if not ok or frame is None:
                    if loop:
                        try:
                            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        except Exception:
                            pass
                        self._next_idx = 0
                        self._last_idx = -1
                        self._last_frame = None
                        target = 0
                        continue
                    self.ended = True
                    self.connected = False
                    return self._last_frame, now
                self._last_frame = frame
                self._last_idx = self._next_idx
                self._next_idx += 1
                self.frames_read += 1
            if self._last_frame is None:
                return None, now
            self._last_frame_at = now
            return self._last_frame, now
        # Unknown frame count: no safe skipping; read one frame per call.
        ok, frame = self.cap.read()
        if not ok or frame is None:
            self.ended = True
            self.connected = False
            return None, now
        self.frames_read += 1
        self._last_frame = frame
        self._last_frame_at = now
        return frame, now

    def reconnect(self) -> bool:
        if self.kind not in ("rtsp", "webcam"):
            return False
        time.sleep(1.5)
        return self.open()

    def release(self) -> None:
        self.close()

    def describe(self) -> dict:
        return {
            "type": self.kind,
            "label": source_label(self.cfg),
            "uri": mask_url(str(self.uri)) if isinstance(self.uri, str) else self.uri,
            "connected": self.connected,
            "width": self.width,
            "height": self.height,
            "fps": round(self.fps, 1) if self.fps else None,
            "error": self.error,
            "ended": self.ended,
        }


def grab_preview_frame(cfg: dict) -> tuple[np.ndarray | None, str]:
    """Grab the best available raw frame for calibration.

    File previews used to keep whichever frame the decoder returned after two
    immediate reads.  At 24 fps that could be frame 1 (40 ms) instead of frame
    0, losing a student's face; and JPEG compression then changed row/face
    boxes enough to flip row-based seat pairing.  Sample a few timestamps and
    keep the frame with the most YuNet faces; the raw array is also retained
    for lossless calibration even though the browser gets a JPEG preview.
    """
    src = VideoSource(cfg)
    if not src.open():
        return None, src.error or "无法打开视频源"
    try:
        frames: list[np.ndarray] = []
        if src.kind in ("file", "sample_real") and src.cap is not None:
            total = int(getattr(src, "total_frames", 0) or 0)
            fps = max(1.0, float(getattr(src, "fps", 25.0) or 25.0))
            if total > 0:
                candidates = sorted({0, min(total - 1, int(round(fps * 0.75))),
                                     min(total - 1, int(round(fps * 1.5)))})
                for idx in candidates:
                    try:
                        src.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                        ok, f = src.cap.read()
                        if ok and f is not None:
                            frames.append(f)
                    except Exception:
                        pass
        if not frames:
            # Live cameras / material with unknown frame count: read a few.
            for _ in range(5 if src.kind == "rtsp" else 3):
                frame, _ = src.read()
                if frame is not None:
                    frames.append(frame)
                    if src.kind == "rtsp":
                        break
        if not frames:
            return None, src.error or "视频源没有返回画面"
        best = frames[0]
        if len(frames) > 1:
            try:
                from .face_detect import detect_face_boxes
                best = max(frames, key=lambda f: len(detect_face_boxes(f)))
            except Exception:
                best = frames[0]
        return best, ""
    finally:
        src.close()


def grab_preview(cfg: dict) -> tuple[bytes | None, str]:
    """Grab one JPEG frame from the configured source for calibration."""
    frame, err = grab_preview_frame(cfg)
    if frame is None:
        return None, err
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    if not ok:
        return None, "画面编码失败"
    return buf.tobytes(), ""
