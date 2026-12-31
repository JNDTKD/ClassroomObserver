"""Windows taskbar identity + explicit Tk window icons.

Tk/PyInstaller apps can show a generic interpreter or Tk icon in the taskbar
when the process has no explicit AppUserModelID, and the overlay window
previously never set an icon at all.  This module gives every window the
application icon and a stable Windows AppUserModelID.
"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

APP_USER_MODEL_ID = "ClassroomObserver.Teacher.Desktop"


def set_app_user_model_id() -> None:
    """Must run before the first top-level window is created."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass


def _apply_win32_icon(root, ico_path: Path) -> None:
    if sys.platform != "win32":
        return
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        ]
        user32.SendMessageW.restype = wintypes.LPARAM

        root.update_idletasks()
        hwnd = root.winfo_id()
        parent = user32.GetParent(hwnd)
        if parent:
            hwnd = parent
        image_icon = 1
        lr_loadfromfile = 0x00000010
        lr_defaultsize = 0x00000040
        wm_seticon = 0x0080
        icon_small = 0
        icon_big = 1
        hicon = user32.LoadImageW(
            None, str(ico_path), image_icon, 0, 0, lr_loadfromfile | lr_defaultsize,
        )
        if hicon:
            user32.SendMessageW(hwnd, wm_seticon, icon_big, hicon)
            user32.SendMessageW(hwnd, wm_seticon, icon_small, hicon)
            # Keep a reference for the lifetime of the window.
            root._classroom_icon_handle = hicon
    except Exception:
        pass


def apply_tk_icon(root, ico_path, png_path=None) -> None:
    """Apply the app icon through Tk and explicit WM_SETICON."""
    set_app_user_model_id()
    ico = Path(ico_path)
    try:
        if ico.exists():
            try:
                root.iconbitmap(default=str(ico))
            except Exception:
                pass
            try:
                root.iconbitmap(str(ico))
            except Exception:
                pass
    except Exception:
        pass
    try:
        if png_path and Path(png_path).exists():
            from tkinter import PhotoImage

            photo = PhotoImage(file=str(png_path))
            root.iconphoto(True, photo)
            root._classroom_icon_photo = photo
    except Exception:
        pass
    if ico.exists():
        _apply_win32_icon(root, ico)
