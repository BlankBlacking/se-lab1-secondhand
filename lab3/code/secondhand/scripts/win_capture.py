# -*- coding: utf-8 -*-
"""用 Win32 PrintWindow API 把 tkinter 窗口渲染成 PNG（不依赖屏幕可见性）。"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from pathlib import Path

from PIL import Image

SRCCOPY = 0x00CC0020
PW_RENDERFULLCONTENT = 0x00000002
DIB_RGB_COLORS = 0


class BitmapInfoHeader(ctypes.Structure):
    """BITMAPINFOHEADER 结构。"""

    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


def capture_window(hwnd: int, width: int, height: int, path: str) -> None:
    """把指定 HWND 的内容抓成 PNG（PrintWindow → DIB → Pillow）。"""
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    hwnd_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bitmap = gdi32.CreateCompatibleBitmap(hwnd_dc, width, height)
    gdi32.SelectObject(mem_dc, bitmap)
    result = user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT)
    print(f"PrintWindow result: {result}")

    header = BitmapInfoHeader()
    header.biSize = ctypes.sizeof(BitmapInfoHeader)
    header.biWidth = width
    header.biHeight = -height  # 自顶向下
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer,
                    ctypes.byref(header), DIB_RGB_COLORS)
    image = Image.frombuffer("RGBX", (width, height), buffer, "raw", "RGBX", 0, 1)
    image = image.convert("RGB")
    image.save(path)
    print(f"saved {path}")

    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(hwnd, hwnd_dc)


def main() -> None:
    """入口：由 gui_shot 脚本调用。"""
    from secondhand.scripts.gui_shot import build_and_capture  # noqa: F401

    raise SystemExit("请使用 python -m secondhand.scripts.gui_shot")


if __name__ == "__main__":
    main()
