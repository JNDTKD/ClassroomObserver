"""原生“学生模式”窗口：只显示摄像头实时画面 + 监控状态。

教师后台仍是浏览器 Web UI（提醒/确认/标定/设置/CSV/退出）。本模块由主程序
（run.py）作为子进程启动：`ClassroomObserver.exe --student-window --port N`
或源码 `python -m app.student_window --port N`。

它通过本机 HTTP API（/api/v1/student、/api/v1/live.jpg?clean=1）读取数据，
不直接访问摄像头，也不展示提醒事件、座位名单或任何设置，方便投屏/给学生看。
"""
from __future__ import annotations

import argparse
import io
import json
import threading
import time
import urllib.request
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

from PIL import Image, ImageTk

from . import __version__
from .config import ROOT
from .winicon import apply_tk_icon, set_app_user_model_id

BG = "#070d18"
BAR = "#0b1424"
TEXT = "#e7eef9"
MUTED = "#8fa3bf"
GREEN = "#22c55e"
AMBER = "#f59e0b"
BLUE = "#60a5fa"
RED = "#f87171"


def _fmt_elapsed(seconds: float) -> str:
    try:
        s = max(0, int(float(seconds)))
    except Exception:
        s = 0
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


class StudentWindow:
    def __init__(self, port: int, fullscreen: bool = False, windowed: bool = False):
        self.base = f"http://127.0.0.1:{int(port)}"
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._frame_bytes: bytes | None = None
        self._frame_seq = 0
        self._drawn_seq = -1
        self._status: dict | None = None
        self._status_ok = False
        self._last_status_ts = 0.0
        self._fullscreen = fullscreen
        self._tk_img = None
        self._resize_job = None
        self._render_pending = False
        self._last_clock = ""

        set_app_user_model_id()
        self.root = tk.Tk()
        self.root.title(f"课堂观察助手 · 学生模式 v{__version__}")
        self.root.configure(bg=BG)
        self.root.minsize(860, 560)
        self.root.geometry("1280x820")
        self._build_ui()
        try:
            apply_tk_icon(self.root, ROOT / "assets" / "icon.ico", ROOT / "assets" / "icon.png")
        except Exception:
            pass
        if not windowed:
            try:
                self.root.state("zoomed")
            except Exception:
                pass
        if fullscreen:
            self.root.after(120, self._enter_fullscreen)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<F11>", self._toggle_fullscreen)
        self.root.bind("<Escape>", self._exit_fullscreen)

        self._worker = threading.Thread(target=self._fetch_loop, name="student-fetch", daemon=True)
        self._worker.start()
        self._tick()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg=BAR, height=88)
        header.pack(fill="x")
        header.pack_propagate(False)
        left = tk.Frame(header, bg=BAR)
        left.pack(side="left", padx=20, pady=12)
        tk.Label(left, text="课堂观察助手", font=("Microsoft YaHei UI", 16, "bold"), fg=TEXT, bg=BAR).pack(side="left")
        badge = tk.Label(left, text=" 学生模式 ", font=("Microsoft YaHei UI", 9, "bold"), fg="#dbeafe", bg="#1d4ed8", padx=6, pady=2)
        badge.pack(side="left", padx=(10, 8))
        tk.Label(left, text=f"v{__version__}", font=("Segoe UI", 9), fg=MUTED, bg=BAR).pack(side="left")

        # Monitoring status lives in the top-right corner (previously at the
        # bottom); the footer keeps only the note and fullscreen hint.
        right = tk.Frame(header, bg=BAR)
        right.pack(side="right", padx=20, pady=8)
        status_row = tk.Frame(right, bg=BAR)
        status_row.pack(anchor="e")
        self.header_dot = tk.Label(status_row, text="●", font=("Segoe UI", 12), fg="#64748b", bg=BAR)
        self.header_dot.pack(side="left")
        self.header_state = tk.Label(status_row, text="连接中…", font=("Microsoft YaHei UI", 10, "bold"), fg=MUTED, bg=BAR)
        self.header_state.pack(side="left", padx=(5, 16))
        self.clock_label = tk.Label(status_row, text="", font=("Consolas", 10), fg=MUTED, bg=BAR)
        self.clock_label.pack(side="left")
        detail_row = tk.Frame(right, bg=BAR)
        detail_row.pack(anchor="e", pady=(5, 0))
        self.audio_label = tk.Label(detail_row, text="音频：—", font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BAR)
        self.audio_label.pack(side="left", padx=(0, 12))
        self.model_label = tk.Label(detail_row, text="模型：—", font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BAR)
        self.model_label.pack(side="left", padx=(0, 12))
        self.camera_label = tk.Label(detail_row, text="摄像头：待机", font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BAR)
        self.camera_label.pack(side="left", padx=(0, 12))
        self.elapsed_label = tk.Label(detail_row, text="观察时长 00:00:00", font=("Consolas", 9), fg=MUTED, bg=BAR)
        self.elapsed_label.pack(side="left")

        self.video_wrap = tk.Frame(self.root, bg="#000000")
        self.video_wrap.pack(fill="both", expand=True, padx=14, pady=(12, 10))
        self.video_wrap.bind("<Configure>", self._on_resize)
        self.video_label = tk.Label(
            self.video_wrap, bg="#000000", fg="#7f93ad",
            text="等待摄像头画面…\n课堂观察助手正在连接本机服务。",
            font=("Microsoft YaHei UI", 14), justify="center",
        )
        self.video_label.pack(fill="both", expand=True)
        self.video_label.bind("<Double-Button-1>", self._toggle_fullscreen)

        bar = tk.Frame(self.root, bg=BAR, height=38)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        self.note_label = tk.Label(
            bar,
            text="本界面仅显示摄像头实时画面与监控状态；提醒、记录与设置请在教师后台查看与确认。",
            font=("Microsoft YaHei UI", 9), fg="#a9bbd4", bg=BAR, anchor="w",
        )
        self.note_label.pack(side="left", padx=20, pady=10)
        tk.Label(bar, text="此程序仍处于测试版，出现问题请及时反馈", font=("Microsoft YaHei UI", 8), fg="#f87171", bg=BAR).pack(side="right", padx=20, pady=10)
        tk.Label(bar, text="F11 全屏 · Esc 退出全屏", font=("Microsoft YaHei UI", 8), fg="#64748b", bg=BAR).pack(side="right", padx=(0, 20), pady=10)

    # -------------------------------------------------------------- fetching
    def _get_json(self, path: str, timeout: float = 2.0) -> dict:
        req = urllib.request.Request(self.base + path, headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _get_bytes(self, path: str, timeout: float = 2.0) -> bytes:
        req = urllib.request.Request(self.base + path, headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()

    def _fetch_loop(self) -> None:
        last_status = 0.0
        while not self._stop.is_set():
            now = time.monotonic()
            if self._status is None or now - last_status >= 0.8:
                last_status = now
                try:
                    st = self._get_json("/api/v1/student")
                    with self._lock:
                        self._status = st
                        self._status_ok = True
                        self._last_status_ts = time.time()
                except Exception:
                    with self._lock:
                        self._status_ok = False
            try:
                data = self._get_bytes("/api/v1/live.jpg?clean=1")
                if data and data[:2] == b"\xff\xd8":
                    with self._lock:
                        self._frame_bytes = data
                        self._frame_seq += 1
            except Exception:
                pass
            self._stop.wait(0.11)

    # ------------------------------------------------------------- rendering
    def _on_resize(self, _event=None) -> None:
        if self._resize_job is not None:
            try:
                self.root.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.root.after(80, self._render_frame)

    def _render_frame(self) -> None:
        self._resize_job = None
        with self._lock:
            data = self._frame_bytes
        if not data:
            return
        try:
            img = Image.open(io.BytesIO(data)).convert("RGB")
            w = max(100, self.video_wrap.winfo_width() - 2)
            h = max(100, self.video_wrap.winfo_height() - 2)
            iw, ih = img.size
            scale = min(w / float(iw), h / float(ih))
            nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
            if (nw, nh) != (iw, ih):
                resample = getattr(Image, "Resampling", Image).LANCZOS
                img = img.resize((nw, nh), resample)
            self._tk_img = ImageTk.PhotoImage(img)
            self.video_label.configure(image=self._tk_img, text="")
            self.video_label.image = self._tk_img
        except Exception:
            pass

    def _apply_status(self, st: dict | None, ok: bool) -> None:
        now = time.strftime("%H:%M:%S")
        if now != self._last_clock:
            self._last_clock = now
            self.clock_label.configure(text=now)
        if not ok or not st:
            self.header_dot.configure(fg=RED)
            self.header_state.configure(text="服务未连接", fg=RED)
            self.audio_label.configure(text="音频：—", fg=MUTED)
            self.model_label.configure(text="模型：—", fg=MUTED)
            self.camera_label.configure(text="摄像头：—", fg=MUTED)
            self.elapsed_label.configure(text="观察时长 00:00:00", fg=MUTED)
            return
        running = bool(st.get("running"))
        alerts = st.get("alerts_enabled", True)
        ended_reason = st.get("ended_reason") or ""
        if running and not alerts:
            state_text, color = "观察中 · 提醒已暂停", AMBER
        elif running:
            state_text, color = "观察中", GREEN
        elif ended_reason:
            state_text, color = "已结束", MUTED
        else:
            state_text, color = "未开始观察", MUTED
        self.header_dot.configure(fg=color)
        self.header_state.configure(text=state_text, fg=color)

        audio = st.get("audio") or {}
        mode = audio.get("mode") or "idle"
        if mode == "audio":
            audio_text = "语音活动" if audio.get("speech") else "环境声"
        elif mode == "visual":
            audio_text = "仅视觉（无音频）"
        elif mode == "unknown":
            audio_text = "音频检测中"
        else:
            audio_text = "—"
        self.audio_label.configure(text="音频：" + audio_text)

        vision_error = st.get("vision_error")
        if vision_error:
            model_text, model_color = "模型异常", RED
        elif st.get("model_ready"):
            model_text, model_color = "AI 就绪", "#86efac"
        else:
            model_text, model_color = "模型未加载", MUTED
        self.model_label.configure(text="模型：" + model_text, fg=model_color)

        source = st.get("source") or {}
        if source.get("error"):
            cam_text, cam_color = "异常", RED
        elif running:
            cam_text, cam_color = ("已连接" if source.get("connected") else "连接中"), ("#86efac" if source.get("connected") else AMBER)
        else:
            cam_text, cam_color = "待机", MUTED
        self.camera_label.configure(text="摄像头：" + cam_text, fg=cam_color)

        elapsed = ((st.get("session") or {}).get("elapsed_seconds") or 0.0)
        self.elapsed_label.configure(text="观察时长 " + _fmt_elapsed(elapsed), fg=TEXT if running else MUTED)

        err = st.get("vision_error") or st.get("last_error") or ""
        if err and running:
            self.note_label.configure(text="监控提示：" + str(err)[:120], fg="#fbbf24")
        else:
            self.note_label.configure(
                text="本界面仅显示摄像头实时画面与监控状态；提醒、记录与设置请在教师后台查看与确认。",
                fg="#a9bbd4",
            )

    def _tick(self) -> None:
        with self._lock:
            seq = self._frame_seq
            st = dict(self._status) if self._status else None
            ok = self._status_ok
        if seq != self._drawn_seq:
            self._drawn_seq = seq
            self._render_frame()
        self._apply_status(st, ok)
        try:
            self.root.after(90, self._tick)
        except Exception:
            pass

    # -------------------------------------------------------------- window
    def _enter_fullscreen(self) -> None:
        try:
            self.root.attributes("-fullscreen", True)
            self._fullscreen = True
        except Exception:
            pass

    def _exit_fullscreen(self, _event=None) -> None:
        if self._fullscreen:
            try:
                self.root.attributes("-fullscreen", False)
            except Exception:
                pass
            self._fullscreen = False

    def _toggle_fullscreen(self, _event=None) -> None:
        if self._fullscreen:
            self._exit_fullscreen()
        else:
            self._enter_fullscreen()

    def _post_quit(self) -> None:
        try:
            req = urllib.request.Request(
                self.base + "/api/app/quit", data=b"{}", method="POST",
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=4).read()
        except Exception:
            pass

    def _on_close(self) -> None:
        if messagebox.askyesno(
            "退出课堂观察助手",
            "退出会停止本场观察、关闭学生模式窗口和教师后台，局域网访问也会中断。\n\n确定退出吗？",
            parent=self.root,
        ):
            self._stop.set()
            self._post_quit()
            try:
                self.root.after(250, self.root.destroy)
            except Exception:
                pass

    def run(self) -> int:
        try:
            self.root.mainloop()
        finally:
            self._stop.set()
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="课堂观察助手 · 学生模式窗口")
    parser.add_argument("--port", type=int, default=8765, help="本机服务端口")
    parser.add_argument("--fullscreen", action="store_true", help="启动即全屏（F11 切换）")
    parser.add_argument("--windowed", action="store_true", help="不自动最大化")
    args = parser.parse_args(argv)
    return StudentWindow(args.port, fullscreen=args.fullscreen, windowed=args.windowed).run()


if __name__ == "__main__":
    raise SystemExit(main())
