from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from .config import source_uri
from .util import mask_url

SAMPLE_RATE = 16000
BYTES_PER_SECOND = SAMPLE_RATE * 2
CHUNK = 3200  # 100 ms


def find_ffmpeg() -> str | None:
    env = None
    try:
        import imageio_ffmpeg
        env = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        env = None
    if env and Path(env).exists():
        return env
    return shutil.which("ffmpeg")


def _creation_flags() -> int:
    if sys.platform == "win32":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


class AudioMonitor:
    """Local, non-recording speech-activity monitor for a camera/video stream.

    It pipes 16 kHz mono PCM from FFmpeg through an energy VAD and stores only
    dB/noise/speech state in memory. No audio is written to disk.
    It does not know *which* student is speaking — the video side provides
    mouth/head evidence. Single-mic audio alone must never identify a seat.
    """

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.src = cfg["source"]
        self.enabled = bool(cfg.get("analysis", {}).get("audio_enabled", True))
        self.available: bool | None = None  # None = probing, True = stream, False = no audio
        self.reason = ""
        self.db: float | None = None
        self.speech = False
        self.noise_floor: float | None = None
        self.last_data_ts: float | None = None
        self.ended = False
        self.proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._db_history: deque[float] = deque(maxlen=300)
        self._speech_history: deque[tuple[float, bool]] = deque(maxlen=100)
        self._last_lines: deque[str] = deque(maxlen=8)
        self._above_count = 0
        self._below_count = 0
        self._chunks = 0

    # ---------------------------------------------------------------- start
    def start(self) -> None:
        if not self.enabled:
            self.available = False
            self.reason = "音频检测已关闭"
            return
        uri = source_uri(self.cfg)
        if uri is None or isinstance(uri, int):
            self.available = False
            self.reason = "当前视频源没有可用音频（本机摄像头模式）"
            return
        if self.src["type"] not in ("rtsp", "file", "sample", "sample_real"):
            self.available = False
            self.reason = "当前视频源没有可用音频"
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.available = False
            self.reason = "未找到 FFmpeg，无法读取摄像头音频（仅视觉模式）"
            return
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "warning", "-nostdin"]
        if self.src["type"] == "rtsp":
            cmd += ["-rtsp_transport", "tcp", "-timeout", "6000000"]
        else:
            cmd += ["-re"]
        cmd += ["-i", str(uri), "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-"]
        try:
            self.proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                creationflags=_creation_flags(),
            )
        except Exception as exc:
            self.available = False
            self.reason = f"无法启动音频读取（{type(exc).__name__}）"
            return
        self._thread = threading.Thread(target=self._read_loop, name="audio-pcm", daemon=True)
        self._stderr_thread = threading.Thread(target=self._stderr_loop, name="audio-stderr", daemon=True)
        self._thread.start()
        self._stderr_thread.start()

    def _stderr_loop(self) -> None:
        proc = self.proc
        if not proc or not proc.stderr:
            return
        try:
            for raw in iter(proc.stderr.readline, b""):
                line = raw.decode("utf-8", "ignore").strip()
                if line:
                    self._last_lines.append(line)
        except Exception:
            pass

    def _read_loop(self) -> None:
        proc = self.proc
        if not proc or not proc.stdout:
            return
        buf = b""
        try:
            while not self._stop.is_set():
                chunk = proc.stdout.read(CHUNK)
                if not chunk:
                    break
                buf += chunk
                while len(buf) >= CHUNK:
                    data, buf = buf[:CHUNK], buf[CHUNK:]
                    self._process_pcm(data)
            self.ended = True
        except Exception:
            self.ended = True
        finally:
            if self.available is None:
                detail = "；".join(list(self._last_lines)[-2:])
                self.available = False
                self.reason = "未检测到摄像头音频流，已切换为仅视觉模式" + (f"（{detail[:120]}）" if detail else "")
            try:
                proc.stdout.close()
            except Exception:
                pass

    def _process_pcm(self, data: bytes) -> None:
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        if samples.size == 0:
            return
        rms = float(np.sqrt(np.mean(samples * samples)))
        db = 20.0 * np.log10(max(rms, 1e-7))
        now = time.time()
        with self._lock:
            self.available = True
            self._chunks += 1
            self.db = round(float(db), 1)
            self.last_data_ts = now
            self._db_history.append(float(db))
            if len(self._db_history) >= 20:
                noise = float(np.percentile(self._db_history, 20))
                self.noise_floor = round(noise, 1)
                threshold = max(-42.0, noise + 8.0)
            else:
                noise = -50.0
                threshold = -42.0
            # A steady loud tone/fan must not count as speech. Real speech has a
            # strong 3-8 Hz envelope modulation; use that as a second cue when
            # the ambient floor is high. VAD only adds supporting evidence; the
            # visual mouth/head cues still gate every alert.
            recent_db = list(self._db_history)[-20:]
            modulation = float(np.std(recent_db)) if len(recent_db) >= 10 else 0.0
            above = (db > threshold) or (db > -38.0 and modulation >= 1.5)
            # Debounce: 200 ms of speech to turn on, 1.2 s of quiet to turn off.
            if above:
                self._above_count += 1
                self._below_count = 0
                if self._above_count >= 2 and not self.speech:
                    self.speech = True
            else:
                self._below_count += 1
                self._above_count = 0
                if self._below_count >= 12 and self.speech:
                    self.speech = False
            self._speech_history.append((now, self.speech))

    # ---------------------------------------------------------------- query
    def recent_active(self, now: float | None = None, window: float = 2.0) -> bool:
        now = now or time.time()
        with self._lock:
            if self.available is not True:
                return False
            if self.last_data_ts is None or now - self.last_data_ts > 3.0:
                return False
            return any(speech and now - ts <= window for ts, speech in self._speech_history)

    def state(self) -> dict:
        with self._lock:
            if self.available is True:
                mode = "audio"
            elif self.available is False:
                mode = "visual"
            else:
                mode = "unknown"
            return {
                "available": self.available,
                "mode": mode,
                "speech": bool(self.speech) if self.available is True else False,
                "db": self.db,
                "noise_floor": self.noise_floor,
                "reason": self.reason,
                "ended": self.ended,
            }

    def stop(self) -> None:
        self._stop.set()
        proc = self.proc
        if proc:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        if self._stderr_thread and self._stderr_thread.is_alive():
            self._stderr_thread.join(timeout=0.5)
        if proc:
            for stream in (getattr(proc, "stdout", None), getattr(proc, "stderr", None)):
                try:
                    if stream is not None:
                        stream.close()
                except Exception:
                    pass
        self.proc = None
        with self._lock:
            self.speech = False
