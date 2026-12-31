"""A small always-on-top reminder badge for use beside Seewo Whiteboard.

It is deliberately a separate process and only reads the local observer API.
It does not inject into, hook, or automate EasiNote. The dashboard is opened in
the default browser; the overlay itself never covers the whole lesson area.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import queue
import sys

if sys.platform == "win32":
    import ctypes.wintypes  # noqa: F401  (needed for MSG below)
import threading
import time
import urllib.request
import webbrowser

from .config import ROOT
from .winicon import apply_tk_icon, set_app_user_model_id

try:
    import tkinter as tk
    from tkinter import font as tkfont
except Exception as exc:  # pragma: no cover
    tk = None
    tkfont = None
    _TK_ERROR = exc
else:
    _TK_ERROR = None

if sys.platform == "win32":
    try:
        import winsound
    except Exception:  # pragma: no cover
        winsound = None
else:
    winsound = None

BG = "#0f172a"
BG_SOFT = "#162033"
FG = "#f8fafc"
MUTED = "#9fb0c7"
AMBER = "#f59e0b"
AMBER_BG = "#3a2a12"
GREEN = "#34d399"
RED = "#f87171"
BLUE = "#60a5fa"

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312


def _set_dpi_aware() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _parse_hotkey(value: str) -> tuple[int, int] | None:
    text = (value or "").upper().replace(" ", "")
    parts = [p for p in text.split("+") if p]
    if not parts:
        return None
    key = parts[-1]
    mods = 0
    for part in parts[:-1]:
        if part in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif part == "ALT":
            mods |= MOD_ALT
        elif part == "SHIFT":
            mods |= MOD_SHIFT
    if len(key) == 1 and ("A" <= key <= "Z" or "0" <= key <= "9"):
        vk = ord(key)
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        vk = 0x70 + int(key[1:]) - 1
    else:
        return None
    return mods | MOD_NOREPEAT, vk


def _hotkey_thread(hotkey: str, q: "queue.Queue[str]") -> None:
    if sys.platform != "win32":
        return
    parsed = _parse_hotkey(hotkey)
    if not parsed:
        return
    mods, vk = parsed
    user32 = ctypes.windll.user32
    if not user32.RegisterHotKey(None, 1, mods, vk):
        return
    try:
        msg = ctypes.wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                q.put("open")
    except Exception:
        pass
    finally:
        try:
            user32.UnregisterHotKey(None, 1)
        except Exception:
            pass


class Overlay:
    def __init__(self, port: int):
        if tk is None:
            raise RuntimeError(f"Tkinter 不可用：{_TK_ERROR}")
        self.port = int(port)
        self.base = f"http://127.0.0.1:{self.port}"
        set_app_user_model_id()
        self.root = tk.Tk()
        self.root.title("课堂观察助手")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.97)
        except Exception:
            pass
        try:
            self.root.wm_attributes("-toolwindow", True)
        except Exception:
            pass
        self.root.configure(bg=BG)
        self.width, self.height = 372, 82
        self._drag_start = None
        self._dragging = False
        self._moved = False
        self._last_pending = 0
        self._last_data: dict | None = None
        self._hidden_for_seewo = False
        self._hotkey_queue: "queue.Queue[str]" = queue.Queue()

        wrapper = tk.Frame(self.root, bg=BG, highlightthickness=1, highlightbackground="#243247")
        wrapper.pack(fill="both", expand=True)
        accent = tk.Frame(wrapper, bg=GREEN, width=4)
        accent.pack(side="left", fill="y")
        self.accent = accent
        body = tk.Frame(wrapper, bg=BG)
        body.pack(side="left", fill="both", expand=True, padx=(14, 12), pady=(10, 8))
        top = tk.Frame(body, bg=BG)
        top.pack(fill="x")
        self.dot = tk.Label(top, text="●", bg=BG, fg=GREEN, font=("Microsoft YaHei UI", 11))
        self.dot.pack(side="left")
        self.title = tk.Label(top, text="课堂观察助手", bg=BG, fg=FG,
                              font=("Microsoft YaHei UI", 11, "bold"))
        self.title.pack(side="left", padx=(6, 0))
        self.badge = tk.Label(top, text="", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 8))
        self.badge.pack(side="right")
        self.subtitle = tk.Label(body, text="正在连接本地服务…", bg=BG, fg=MUTED,
                                 font=("Microsoft YaHei UI", 9), anchor="w", justify="left")
        self.subtitle.pack(fill="x", pady=(6, 0))
        self.hint = tk.Label(body, text="点击打开教师后台", bg=BG, fg="#6f829b",
                             font=("Microsoft YaHei UI", 8), anchor="w")
        self.hint.pack(fill="x", pady=(3, 0))

        for widget in (wrapper, body, top, self.dot, self.title, self.badge, self.subtitle, self.hint):
            widget.bind("<ButtonPress-1>", self._on_press)
            widget.bind("<B1-Motion>", self._on_motion)
            widget.bind("<ButtonRelease-1>", self._on_release)
            widget.bind("<Button-3>", self._on_menu)

        try:
            apply_tk_icon(self.root, ROOT / "assets" / "icon.ico", ROOT / "assets" / "icon.png")
        except Exception:
            pass
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="打开教师后台（本机浏览器）", command=self._open_dashboard)
        self.menu.add_command(label="复制局域网链接（手机教师后台）", command=self._copy_lan)
        self.menu.add_separator()
        self.menu.add_command(label="暂停提醒（观察继续）", command=lambda: self._set_alerts(False))
        self.menu.add_command(label="恢复提醒", command=lambda: self._set_alerts(True))
        self.menu.add_command(label="停止观察（结束本场）", command=self._stop_session)
        self.menu.add_separator()
        self.menu.add_command(label="退出课堂观察助手（含服务）", command=self._quit_app)

        self._position_top_right()
        self.root.after(300, self._poll)
        self.root.after(200, self._hotkey_poll)
        self.root.protocol("WM_DELETE_WINDOW", self._quit)
        self._hotkey_started = False

    # ------------------------------------------------------------- geometry
    def _position_top_right(self) -> None:
        try:
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = max(0, sw - self.width - 22)
            y = 20
            self.root.geometry(f"{self.width}x{self.height}+{x}+{y}")
        except Exception:
            pass

    def _hotkey_from_last_data(self) -> str:
        try:
            data = self._fetch("/api/overlay", timeout=0.8)
            return str(data.get("hotkey") or "Ctrl+Alt+Shift+O")
        except Exception:
            return "Ctrl+Alt+Shift+O"

    # -------------------------------------------------------------- network
    def _fetch(self, path: str, timeout: float = 1.5) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _post(self, path: str, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            resp.read()

    # --------------------------------------------------------------- events
    def _on_press(self, event) -> None:
        self._drag_start = (event.x_root, event.y_root, self.root.winfo_x(), self.root.winfo_y())
        self._dragging = True
        self._moved = False

    def _on_motion(self, event) -> None:
        if not self._dragging or not self._drag_start:
            return
        x0, y0, wx, wy = self._drag_start
        dx, dy = event.x_root - x0, event.y_root - y0
        if abs(dx) + abs(dy) > 4:
            self._moved = True
        self.root.geometry(f"+{wx + dx}+{wy + dy}")

    def _on_release(self, event) -> None:
        self._dragging = False
        if not self._moved:
            self._open_dashboard()
        self._drag_start = None

    def _on_menu(self, event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                self.menu.grab_release()
            except Exception:
                pass

    def _open_dashboard(self) -> None:
        try:
            webbrowser.open(self.base + "/")
        except Exception:
            pass

    def _stop_session(self) -> None:
        try:
            self._post("/api/session/stop", {})
            self.hint.configure(text="已停止观察（本场记录保留）")
        except Exception:
            pass

    def _set_alerts(self, enabled: bool) -> None:
        try:
            self._post("/api/alerts", {"enabled": enabled})
        except Exception:
            pass
        self._poll()

    def _copy_lan(self) -> None:
        try:
            net = (self._last_data or {}).get("network") or {}
            url = net.get("lan_url") or ""
            if not url:
                self.hint.configure(text="当前仅本机访问，没有局域网链接")
                return
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            self.hint.configure(text="已复制教师后台链接（打开后登录）")
        except Exception:
            pass

    def _quit(self) -> None:
        try:
            self.root.destroy()
        except Exception:
            pass

    def _quit_app(self) -> None:
        try:
            self._post("/api/app/quit", {})
        except Exception:
            pass
        try:
            self.root.after(450, self._quit)
        except Exception:
            self._quit()

    def _hotkey_poll(self) -> None:
        try:
            while True:
                action = self._hotkey_queue.get_nowait()
                if action == "open":
                    self.root.deiconify()
                    self.root.lift()
                    self._open_dashboard()
        except queue.Empty:
            pass
        except Exception:
            pass
        try:
            self.root.after(200, self._hotkey_poll)
        except Exception:
            pass

    # --------------------------------------------------------------- render
    def _show(self, data: dict) -> None:
        pending = int(data.get("pending_count") or 0)
        running = bool(data.get("running"))
        alerts = bool(data.get("alerts_enabled", True))
        audio_mode = data.get("audio_mode") or "idle"
        seewo = bool(data.get("seewo_running"))
        self._last_data = data
        only_seewo = bool(data.get("only_when_seewo"))
        if only_seewo and not seewo:
            if not self._hidden_for_seewo:
                self.root.withdraw()
                self._hidden_for_seewo = True
            return
        if self._hidden_for_seewo:
            self.root.deiconify()
            self._hidden_for_seewo = False

        if not running:
            if data.get("last_error"):
                self.accent.configure(bg=RED)
                self.dot.configure(fg=RED)
                self.title.configure(text="课堂观察助手")
                self.subtitle.configure(text="服务启动失败，请查看面板")
            elif data.get("ended_reason"):
                self.accent.configure(bg=BLUE)
                self.dot.configure(fg=BLUE)
                self.title.configure(text="课堂观察 · 已结束")
                self.subtitle.configure(text=str(data.get("ended_reason")))
            else:
                self.accent.configure(bg=BLUE)
                self.dot.configure(fg=BLUE)
                self.title.configure(text="课堂观察助手")
                self.subtitle.configure(text="尚未开始观察 · 点击打开教师后台")
            self.badge.configure(text="")
            self.hint.configure(text="点击打开教师后台")
        elif not alerts:
            self.accent.configure(bg="#64748b")
            self.dot.configure(fg="#94a3b8")
            self.title.configure(text="课堂观察 · 提醒已暂停")
            self.subtitle.configure(text="检测仍可继续，新提醒暂不弹出")
            self.badge.configure(text="希沃" if seewo else "")
            self.hint.configure(text="右键恢复提醒 · 点击打开教师后台")
        elif pending > 0:
            self.accent.configure(bg=AMBER)
            self.dot.configure(fg=AMBER)
            self.title.configure(text=f"疑似交谈 {pending} 条待确认")
            latest = data.get("latest") or {}
            labels = latest.get("seat_labels") or []
            seat_txt = " ↔ ".join(labels) if labels else "课堂中"
            clock = latest.get("start_clock") or ""
            self.subtitle.configure(text=f"{seat_txt}  {clock}".strip(), fg="#fde68a")
            self.badge.configure(text="希沃" if seewo else "")
            self.hint.configure(text="点击打开教师后台并确认 · 右键可暂停/停止")
        else:
            self.accent.configure(bg=GREEN)
            self.dot.configure(fg=GREEN)
            self.title.configure(text="课堂观察中")
            if audio_mode == "visual":
                sub = "仅视觉模式（未检测到音频）"
            elif audio_mode == "audio":
                sub = "语音活动" if data.get("audio_speech") else "环境声监测中"
            else:
                sub = "正在等待画面/音频"
            if seewo:
                sub += " · 希沃白板运行中"
            self.subtitle.configure(text=sub, fg=MUTED)
            self.badge.configure(text="")
            self.hint.configure(text="点击打开教师后台 · 右键可暂停提醒/停止观察")
        # Reset subtitle colour in non-alert states.
        if not (running and alerts and pending > 0):
            self.subtitle.configure(fg=MUTED)
        if data.get("sound_on_alert") and pending > self._last_pending and pending > 0 and alerts:
            try:
                if winsound:
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:
                pass
        self._last_pending = pending

    def _poll(self) -> None:
        try:
            data = self._fetch("/api/overlay")
            if self._last_data is None:
                self._ensure_hotkey(data)
            self._show(data)
        except Exception:
            if self._hidden_for_seewo:
                try:
                    self.root.deiconify()
                except Exception:
                    pass
                self._hidden_for_seewo = False
            self.accent.configure(bg=RED)
            self.dot.configure(fg=RED)
            self.title.configure(text="课堂观察 · 服务未连接")
            self.subtitle.configure(text="请确认课堂观察助手仍在运行", fg=RED)
            self.badge.configure(text="")
            self.hint.configure(text="点击重试打开教师后台")
        try:
            self.root.after(1500, self._poll)
        except Exception:
            pass

    def _ensure_hotkey(self, data: dict) -> None:
        if self._hotkey_started:
            return
        hotkey = data.get("hotkey") or "Ctrl+Alt+Shift+O"
        self._hotkey_started = True
        threading.Thread(target=_hotkey_thread, args=(hotkey, self._hotkey_queue), daemon=True).start()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    _set_dpi_aware()
    try:
        Overlay(args.port).run()
    except Exception as exc:
        print(f"overlay failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
