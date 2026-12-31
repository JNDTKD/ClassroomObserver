from __future__ import annotations

import argparse
import ctypes
import logging
import multiprocessing
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent
    if str(APP_DIR) not in sys.path:
        sys.path.insert(0, str(APP_DIR))

from app import __version__  # noqa: E402
from app.config import DATA_DIR, ensure_dirs, load_config, save_config  # noqa: E402
from app.pipeline import Pipeline  # noqa: E402
from app.server import AppState, create_server  # noqa: E402
from app.store import Store  # noqa: E402

log = logging.getLogger("classroom")


def setup_logging() -> None:
    log_dir = DATA_DIR / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        log_dir = Path(os.environ.get("TEMP", ".")) / "ClassroomObserver" / "logs"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    # Windowed (PyInstaller) apps can have stdout/stderr set to None.
    if sys.stdout is not None:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(fmt)
        root_logger.addHandler(stream)
    try:
        file_handler = logging.FileHandler(log_dir / "observer.log", encoding="utf-8")
        file_handler.setFormatter(fmt)
        root_logger.addHandler(file_handler)
    except OSError:
        pass


def show_error_dialog(title: str, message: str) -> None:
    try:
        if os.name == "nt":
            ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x10)
        elif sys.stderr is not None:
            print(f"{title}: {message}", file=sys.stderr)
    except Exception:
        pass


def open_ui(url: str) -> None:
    """Prefer an app-style Edge/Chrome window; fall back to the default browser."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    for exe in candidates:
        if not Path(exe).exists():
            continue
        try:
            subprocess.Popen([exe, f"--app={url}", "--window-size=1440,960"], creationflags=flags)
            return
        except Exception:
            continue
    try:
        webbrowser.open(url)
    except Exception:
        pass


def spawn_overlay(port: int) -> subprocess.Popen | None:
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    if FROZEN:
        cmd = [sys.executable, "--overlay", "--port", str(port)]
    else:
        cmd = [sys.executable, "-m", "app.overlay", "--port", str(port)]
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        proc = subprocess.Popen(cmd, cwd=str(APP_DIR), env=env, creationflags=flags)
        log.info("Seewo companion overlay started (pid=%s)", proc.pid)
        return proc
    except Exception as exc:
        log.warning("无法启动悬浮窗：%s", exc)
        return None


def spawn_student_window(port: int) -> subprocess.Popen | None:
    """Native 'student mode' window: live clean camera feed + monitoring status."""
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    if FROZEN:
        cmd = [sys.executable, "--student-window", "--port", str(port)]
    else:
        cmd = [sys.executable, "-m", "app.student_window", "--port", str(port)]
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        proc = subprocess.Popen(cmd, cwd=str(APP_DIR), env=env, creationflags=flags)
        log.info("student-mode window started (pid=%s)", proc.pid)
        return proc
    except Exception as exc:
        log.warning("无法启动学生模式窗口：%s", exc)
        return None


def run_overlay_only(argv: list[str]) -> int:
    """Frozen exe mode: act as the companion overlay process."""
    from app.overlay import main as overlay_main
    sys.argv = [sys.argv[0]] + [a for a in argv if a != "--overlay"]
    overlay_main()
    return 0


def run_student_only(argv: list[str]) -> int:
    """Frozen exe mode: act as the native student-mode window."""
    from app.student_window import main as student_main
    return student_main([a for a in argv if a != "--student-window"])


def main() -> int:
    try:
        from app.winicon import set_app_user_model_id
        set_app_user_model_id()
    except Exception:
        pass
    if "--overlay" in sys.argv:
        return run_overlay_only(sys.argv[1:])
    if "--student-window" in sys.argv:
        return run_student_only(sys.argv[1:])

    parser = argparse.ArgumentParser(description="课堂观察助手 (本地原型)")
    parser.add_argument("--host", default="0.0.0.0",
                        help="监听地址（默认 0.0.0.0，允许同一局域网访问；仅本机用 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8765, help="端口（被占用时会自动尝试后续端口）")
    parser.add_argument("--no-browser", action="store_true", help="兼容旧参数：默认不再自动打开浏览器")
    parser.add_argument("--open-web", action="store_true", help="启动时同时在浏览器打开教师后台")
    parser.add_argument("--no-student-window", action="store_true", help="不启动学生模式窗口（仅后台/测试）")
    parser.add_argument("--no-overlay", action="store_true", help="不启动希沃悬浮窗")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args()
    if args.version:
        if sys.stdout is not None:
            print(__version__)
        return 0

    ensure_dirs()
    setup_logging()
    cfg = load_config()
    # Alerts pause is a per-class decision, not a permanent preference: always
    # start a new launch with reminders enabled (teachers can pause again).
    if cfg.get("analysis", {}).get("alerts_enabled") is False:
        cfg.setdefault("analysis", {})["alerts_enabled"] = True
        try:
            save_config(cfg)
        except Exception:
            log.warning("无法把提醒状态重置为开启", exc_info=True)
    store = Store()
    removed = store.cleanup(cfg.get("privacy", {}).get("retention_days", 7))
    if removed:
        log.info("已按保留策略清理 %d 条过期事件", removed)
    pipeline = Pipeline(store, cfg)
    app_state = AppState(store, pipeline, cfg, host=args.host, port=args.port)
    server = None
    started_port = args.port
    for candidate in range(args.port, args.port + 10):
        try:
            server = create_server(args.host, candidate, app_state)
            started_port = candidate
            break
        except OSError as exc:
            if candidate == args.port + 9:
                msg = f"无法监听端口 {args.port}–{args.port + 9}：{exc}"
                log.error(msg)
                if FROZEN:
                    show_error_dialog("课堂观察助手启动失败", msg + "\n\n请关闭占用端口的程序后重试。")
                else:
                    print(msg)
                return 1
            log.warning("端口 %s 被占用，尝试 %s", candidate, candidate + 1)
    assert server is not None
    app_state.port = started_port
    url = f"http://127.0.0.1:{started_port}/"
    net = app_state.network_info()
    log.info("课堂观察助手 v%s 已启动：%s", __version__, url)
    log.info("数据目录：%s", DATA_DIR)
    if net["lan_enabled"] and net["lan_url"]:
        log.info("连上学校网络后访问 本机IP＋端口 即可访问：%s", net["lan_url"])
        log.info("本机IP：%s  端口：%s（直接打开即可到教师后台登录页）", net["lan_ip"], net["port"])
        log.info("登录方式：首次访问设置管理员名称+密码；其他老师用邀请码登录；自动登录同一IP 2周免登录。")
        log.info("局域网访问需要放行 Windows 防火墙；安装程序会添加规则，或点击界面“放行端口（管理员）”。")
    else:
        log.info("当前仅本机访问；局域网访问请用默认 --host 0.0.0.0（并放行防火墙）。")
    log.info("学生模式窗口：只显示实时画面 + 监控状态；教师后台：点击悬浮窗/按热键 Ctrl+Alt+Shift+O，或访问上面的局域网链接。")
    log.info("使用提示：在教师后台先登录/设置管理员，抓拍并标定座位，再点击“开始观察”。建议仅在获授权的真实课堂使用。")
    if args.host not in ("127.0.0.1", "localhost"):
        log.warning("局域网登录已启用；请勿把管理员密码/邀请码发给学生、家长或无关人员。")

    # Warm the calibration preview for local sample/file sources without blocking startup.
    if cfg["source"]["type"] in ("sample", "file"):
        threading.Thread(target=pipeline.refresh_preview, name="preview-warm", daemon=True).start()

    student_proc = None
    if not args.no_student_window:
        student_proc = spawn_student_window(started_port)

    overlay_proc = None
    if not args.no_overlay and cfg.get("seewo", {}).get("overlay_enabled", True):
        overlay_proc = spawn_overlay(started_port)

    if args.open_web and not args.no_browser:
        def _open():
            time.sleep(0.9)
            try:
                open_ui(url)
            except Exception:
                log.exception("failed to open teacher web UI")
        threading.Thread(target=_open, daemon=True).start()

    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        log.info("正在退出…")
    finally:
        try:
            server.shutdown()
        except Exception:
            pass
        try:
            pipeline.shutdown()
        except Exception:
            log.exception("pipeline shutdown failed")
        for child in (student_proc, overlay_proc):
            if child is not None:
                try:
                    child.terminate()
                except Exception:
                    pass
                try:
                    child.wait(timeout=2)
                except Exception:
                    pass
        try:
            store.close()
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    # Required on Windows before spawning the independent vision-group workers;
    # in a PyInstaller frozen app this intercepts --multiprocessing-fork.
    multiprocessing.freeze_support()
    try:
        code = main()
    except SystemExit:
        raise
    except Exception as exc:  # windowed exe has no console; surface fatal errors
        try:
            logging.getLogger("classroom").exception("fatal startup error")
        except Exception:
            pass
        if FROZEN or getattr(sys, "stdout", None) is None:
            show_error_dialog("课堂观察助手启动失败", f"{type(exc).__name__}: {exc}\n\n日志位置：{DATA_DIR / 'logs' / 'observer.log'}")
        else:
            raise
        code = 1
    raise SystemExit(code)
