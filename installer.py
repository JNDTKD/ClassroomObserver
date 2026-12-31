"""课堂观察助手 Windows 安装程序（Tkinter / PyInstaller）。

- 安装到当前用户 %LOCALAPPDATA%\\ClassroomObserver，不需要管理员权限；
- 可创建桌面/开始菜单快捷方式；
- 可选通过 UAC 添加 Windows 防火墙规则，让同一学校网络的其他设备访问；
- 支持 --silent 静默安装（用于自动化测试/批量部署）。
"""
from __future__ import annotations

import argparse
import base64
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

APP_VERSION = "0.1.9-rc1"
APP_NAME = "课堂观察助手"
APP_EXE = "ClassroomObserver.exe"
RULE_NAME = "ClassroomObserver"


# ------------------------------------------------------------------ helpers
def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


def _app_icon() -> str:
    base = _base_dir()
    for p in (base / "icon.ico", base / "assets" / "icon.ico"):
        if p.exists():
            return str(p)
    return ""


def _payload_path(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    if getattr(sys, "frozen", False):
        p = _base_dir() / "payload.zip"
        if p.exists():
            return p
    for p in (_base_dir() / "payload.zip", _base_dir() / "dist_app" / "payload.zip"):
        if p.exists():
            return p
    raise FileNotFoundError("找不到安装数据 payload.zip（发布包应内嵌；开发时可用 --payload 指定）")


def _default_target() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "ClassroomObserver"


def _decode(data: bytes) -> str:
    for enc in ("utf-8", "mbcs", "gbk"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", "ignore")


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _clean_ps_output(text: str) -> str:
    """Turn PowerShell CLIXML/verbose errors into a short human-readable string."""
    if "<Objs" in text:
        text = re.sub(r"<[^>]+>", " ", text)
        text = text.replace("_x000D_", " ").replace("_x000A_", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:500]


def _run_ps(script: str, timeout: int = 90) -> tuple[bool, str]:
    """Run a PowerShell script without elevation; return (ok, output)."""
    try:
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            capture_output=True, timeout=timeout, creationflags=flags,
        )
        text = _decode(proc.stdout or b"") + _decode(proc.stderr or b"")
        return proc.returncode == 0, _clean_ps_output(text)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _run_elevated_ps(script: str, timeout: int = 180) -> tuple[bool, str]:
    """Trigger UAC once and run a PowerShell script elevated, waiting for it."""
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    outer = (
        "$ErrorActionPreference='Stop'; "
        f"$p = Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{encoded}') "
        "-Verb RunAs -Wait -PassThru; exit $p.ExitCode"
    )
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", outer],
            capture_output=True, timeout=timeout, creationflags=flags,
        )
        text = _decode(proc.stdout or b"") + _decode(proc.stderr or b"")
        return proc.returncode == 0, _clean_ps_output(text)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def app_running() -> bool:
    if os.name != "nt":
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.check_output(
            ["tasklist", "/FI", f"IMAGENAME eq {APP_EXE}"],
            timeout=8, creationflags=flags, stderr=subprocess.DEVNULL,
        )
        return APP_EXE.lower() in _decode(out).lower()
    except Exception:
        return False


def extract_payload(payload: Path, target: Path, log=print) -> Path:
    """Extract the bundled app to target, preserving existing data/."""
    target.mkdir(parents=True, exist_ok=True)
    exe = target / APP_EXE
    if app_running():
        raise RuntimeError("课堂观察助手正在运行。请先退出（主界面“设置 → 退出课堂观察助手”或右键悬浮窗退出），再安装。")
    # Replace program files but preserve data/ (events, config, uploads).
    internal = target / "_internal"
    if internal.exists():
        shutil.rmtree(internal, ignore_errors=True)
    if exe.exists():
        try:
            exe.unlink()
        except OSError as exc:
            raise RuntimeError(f"无法替换正在使用的程序文件：{exc}") from exc
    log(f"正在解压程序到 {target} …")
    with zipfile.ZipFile(payload) as z:
        z.extractall(target)
    if not exe.exists():
        raise RuntimeError("安装数据不完整：未找到 ClassroomObserver.exe")
    return exe


def create_shortcuts(target: Path, exe: Path, log=print) -> tuple[bool, str]:
    script = f"""
$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$target = {_ps_quote(str(target))}
$exe = {_ps_quote(str(exe))}
$desktop = $env:CO_DESKTOP_DIR
if (-not $desktop) {{ $desktop = [Environment]::GetFolderPath('Desktop') }}
$programs = $env:CO_PROGRAMS_DIR
if (-not $programs) {{ $programs = [Environment]::GetFolderPath('Programs') }}
if ($desktop) {{
  $s = $ws.CreateShortcut((Join-Path $desktop '课堂观察助手.lnk'))
  $s.TargetPath = $exe
  $s.WorkingDirectory = $target
  $s.IconLocation = "$exe,0"
  $s.Description = '课堂观察助手 - 本地课堂观察与提醒'
  $s.Save()
}}
if ($programs) {{
  $s2 = $ws.CreateShortcut((Join-Path $programs '课堂观察助手.lnk'))
  $s2.TargetPath = $exe
  $s2.WorkingDirectory = $target
  $s2.IconLocation = "$exe,0"
  $s2.Description = '课堂观察助手 - 本地课堂观察与提醒'
  $s2.Save()
}}
Write-Output 'shortcuts-ok'
"""
    ok, out = _run_ps(script, timeout=60)
    log("创建桌面/开始菜单快捷方式：" + ("完成" if ok else f"失败（{out or '未知错误'}）"))
    return ok, out


def install_firewall(exe: Path, log=print) -> tuple[bool, str]:
    """Add a program-based inbound firewall rule via a single UAC prompt."""
    script = f"""
$ErrorActionPreference = 'Stop'
Remove-NetFirewallRule -DisplayName {_ps_quote(RULE_NAME)} -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName {_ps_quote(RULE_NAME)} -Direction Inbound -Action Allow -Program {_ps_quote(str(exe))} -Profile Any -Enabled True | Out-Null
Write-Output 'firewall-ok'
"""
    log("正在请求管理员权限以放行 Windows 防火墙（会弹出 UAC）…")
    ok, out = _run_elevated_ps(script, timeout=180)
    if ok:
        log("防火墙规则已添加（允许 ClassroomObserver.exe 入站）。")
    else:
        log("未添加防火墙规则（可能取消了 UAC）。之后可在主界面点击“放行端口（管理员）”，或手动放行。")
    return ok, out


def launch_app(exe: Path, target: Path, log=print) -> bool:
    try:
        subprocess.Popen([str(exe)], cwd=str(target))
        log("已启动课堂观察助手。")
        return True
    except Exception as exc:
        log(f"启动失败：{exc}")
        return False


def do_install(target: Path, payload: Path, shortcuts: bool = True, firewall: bool = True,
               launch: bool = True, log=print) -> dict:
    result = {"ok": False, "target": str(target), "exe": "", "shortcuts": False,
              "firewall": False, "launched": False, "error": ""}
    try:
        exe = extract_payload(payload, target, log=log)
        result["exe"] = str(exe)
        if shortcuts:
            ok, _ = create_shortcuts(target, exe, log=log)
            result["shortcuts"] = ok
        if firewall:
            ok, _ = install_firewall(exe, log=log)
            result["firewall"] = ok
        if launch:
            result["launched"] = launch_app(exe, target, log=log)
        result["ok"] = True
    except Exception as exc:
        result["error"] = str(exc)
        log(f"安装失败：{exc}")
    return result


def _log_file() -> Path:
    base = Path(os.environ.get("TEMP") or tempfile.gettempdir())
    return base / "ClassroomObserver-install.log"


def _write_log(message: str) -> None:
    try:
        path = _log_file()
        with path.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + message + "\n")
    except Exception:
        pass


# ------------------------------------------------------------------ GUI
def run_gui(payload: Path) -> int:
    import tkinter as tk
    from tkinter import messagebox, ttk

    target = _default_target()
    root = tk.Tk()
    root.title(f"{APP_NAME} 安装程序 v{APP_VERSION}")
    root.geometry("620x660")
    root.minsize(580, 620)
    icon = _app_icon()
    if icon:
        try:
            root.iconbitmap(icon)
        except Exception:
            pass
    root.configure(bg="#f6f8fc")

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Primary.TButton", font=("Microsoft YaHei UI", 10, "bold"))

    # Header
    header = tk.Frame(root, bg="#1d4ed8", height=108)
    header.pack(fill="x")
    header.pack_propagate(False)
    tk.Label(header, text=f"{APP_NAME} 安装程序", font=("Microsoft YaHei UI", 19, "bold"),
             fg="white", bg="#1d4ed8").pack(anchor="w", padx=24, pady=(20, 2))
    tk.Label(header, text=f"v{APP_VERSION} · 本地课堂观察与提醒 · 教室电脑本地运行，不依赖云端",
             font=("Microsoft YaHei UI", 9), fg="#dbeafe", bg="#1d4ed8").pack(anchor="w", padx=24)

    body = tk.Frame(root, bg="#f6f8fc")
    body.pack(fill="both", expand=True, padx=22, pady=14)

    tk.Label(body, text="安装位置（当前用户，无需管理员权限）", font=("Microsoft YaHei UI", 9, "bold"),
             bg="#f6f8fc", fg="#26364f").pack(anchor="w")
    path_row = tk.Frame(body, bg="#f6f8fc")
    path_row.pack(fill="x", pady=(3, 10))
    path_var = tk.StringVar(value=str(target))
    ttk.Entry(path_row, textvariable=path_var, state="readonly").pack(side="left", fill="x", expand=True)
    tk.Label(body, text="安装不会删除已有 data\\（事件、设置、上传视频会保留）；覆盖程序前请先退出正在运行的课堂观察助手。",
             font=("Microsoft YaHei UI", 8), bg="#f6f8fc", fg="#6b7a90", wraplength=540, justify="left").pack(anchor="w")

    opts = tk.Frame(body, bg="#f6f8fc")
    opts.pack(fill="x", pady=(10, 4))
    var_shortcuts = tk.BooleanVar(value=True)
    var_firewall = tk.BooleanVar(value=True)
    var_launch = tk.BooleanVar(value=True)
    ttk.Checkbutton(opts, text="创建桌面与开始菜单快捷方式", variable=var_shortcuts).pack(anchor="w", pady=2)
    ttk.Checkbutton(opts, text="放行 Windows 防火墙（让同一学校网络的其他设备访问；会弹出 UAC）", variable=var_firewall).pack(anchor="w", pady=2)
    ttk.Checkbutton(opts, text="安装完成后启动课堂观察助手", variable=var_launch).pack(anchor="w", pady=2)

    tk.Label(body, text="启动后主界面顶部会显示：连上学校网络后访问 本机IP＋端口 即可访问；IP 为 ipconfig 的真实 IP，端口为实际监听端口。",
             font=("Microsoft YaHei UI", 8), bg="#f6f8fc", fg="#6b7a90", wraplength=540, justify="left").pack(anchor="w", pady=(8, 8))

    log_box = tk.Text(body, height=7, bg="#0f1b2d", fg="#d5e3f7", insertbackground="white",
                      font=("Consolas", 9), relief="flat", wrap="word")
    log_box.pack(fill="both", expand=True)
    log_box.configure(state="disabled")

    status_var = tk.StringVar(value="准备就绪。点击“开始安装”。")
    status = tk.Label(body, textvariable=status_var, font=("Microsoft YaHei UI", 9), bg="#f6f8fc", fg="#33465f")
    status.pack(anchor="w", pady=(8, 6))

    buttons = tk.Frame(body, bg="#f6f8fc")
    buttons.pack(fill="x")
    btn_install = ttk.Button(buttons, text="开始安装", style="Primary.TButton")
    btn_open = ttk.Button(buttons, text="打开安装目录", state="disabled")
    btn_done = ttk.Button(buttons, text="完成", state="disabled")
    btn_install.pack(side="left")
    btn_open.pack(side="left", padx=(8, 0))
    btn_done.pack(side="right")

    q: queue.Queue = queue.Queue()
    installing = {"value": False}

    def append_log(text: str) -> None:
        log_box.configure(state="normal")
        log_box.insert("end", text.rstrip() + "\n")
        log_box.see("end")
        log_box.configure(state="disabled")
        _write_log(text)

    def ui_log(text: str) -> None:
        q.put(("log", text))

    def worker() -> None:
        try:
            res = do_install(Path(path_var.get()), payload, shortcuts=var_shortcuts.get(),
                             firewall=var_firewall.get(), launch=var_launch.get(), log=ui_log)
        except Exception as exc:
            res = {"ok": False, "error": str(exc)}
        q.put(("done", res))

    def poll() -> None:
        try:
            while True:
                kind, payload_item = q.get_nowait()
                if kind == "log":
                    append_log(payload_item)
                    status_var.set(payload_item[:80])
                elif kind == "done":
                    installing["value"] = False
                    btn_install.configure(state="normal")
                    if payload_item.get("ok"):
                        status_var.set("安装完成。启动后主界面会显示真实本机 IP 与端口。")
                        append_log("安装完成。")
                        btn_open.configure(state="normal")
                        btn_done.configure(state="normal")
                        if not var_launch.get():
                            btn_install.configure(text="重新安装")
                        else:
                            btn_install.configure(text="重新安装")
                        if not payload_item.get("shortcuts"):
                            append_log("提示：快捷方式未创建成功；可直接运行安装目录中的 ClassroomObserver.exe。")
                        if not payload_item.get("firewall"):
                            append_log("提示：防火墙未放行；如其他设备打不开，启动后在主界面点击“放行端口（管理员）”。")
                    else:
                        status_var.set("安装失败，请查看日志。")
                        append_log("安装失败：" + str(payload_item.get("error") or "未知错误"))
                        messagebox.showerror("安装失败", str(payload_item.get("error") or "未知错误"), parent=root)
                        btn_done.configure(state="normal")
                        btn_install.configure(state="normal")
                    return
        except queue.Empty:
            pass
        root.after(120, poll)

    def start_install() -> None:
        if installing["value"]:
            return
        installing["value"] = True
        btn_install.configure(state="disabled")
        btn_open.configure(state="disabled")
        btn_done.configure(state="disabled")
        status_var.set("正在安装，请稍候…")
        append_log(f"=== {APP_NAME} v{APP_VERSION} 安装开始 ===")
        threading.Thread(target=worker, daemon=True).start()
        root.after(100, poll)

    def open_dir() -> None:
        try:
            os.startfile(path_var.get())  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showinfo("打开目录", str(exc), parent=root)

    def finish() -> None:
        root.destroy()

    btn_install.configure(command=start_install)
    btn_open.configure(command=open_dir)
    btn_done.configure(command=finish)
    root.protocol("WM_DELETE_WINDOW", finish)
    root.mainloop()
    return 0


# ------------------------------------------------------------------ CLI
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} 安装程序")
    parser.add_argument("--silent", action="store_true", help="静默安装，不显示界面")
    parser.add_argument("--target", default="", help="安装目录（默认 %%LOCALAPPDATA%%\\ClassroomObserver）")
    parser.add_argument("--payload", default="", help="payload.zip 路径（开发/测试用）")
    parser.add_argument("--no-shortcuts", action="store_true")
    parser.add_argument("--no-firewall", action="store_true")
    parser.add_argument("--no-launch", action="store_true")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)
    if args.version:
        if sys.stdout is not None:
            print(APP_VERSION)
        return 0
    try:
        payload = _payload_path(args.payload or None)
    except Exception as exc:
        if args.silent:
            _write_log(f"安装失败：{exc}")
            return 1
        try:
            import tkinter as tk
            from tkinter import messagebox
            r = tk.Tk(); r.withdraw()
            messagebox.showerror("安装失败", str(exc))
            r.destroy()
        except Exception:
            pass
        return 1
    if args.silent:
        target = Path(args.target).expanduser() if args.target else _default_target()
        log_lines: list[str] = []

        def log(msg: str) -> None:
            log_lines.append(str(msg))
            _write_log(str(msg))
            if sys.stdout is not None:
                print(msg, flush=True)

        res = do_install(target, payload, shortcuts=not args.no_shortcuts,
                         firewall=not args.no_firewall, launch=not args.no_launch, log=log)
        log(f"RESULT {res}")
        return 0 if res.get("ok") else 1
    return run_gui(payload)


if __name__ == "__main__":
    raise SystemExit(main())
