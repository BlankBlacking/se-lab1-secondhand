# -*- coding: utf-8 -*-
"""GUI 截图工具：把 tkinter 界面按窗口渲染到 PNG（报告《运行结果》素材）。

使用 Win32 PrintWindow API（见 win_capture.py），不依赖窗口在屏幕上的
可见位置；无桌面会话的环境会自动回退为跳过截图。
用法：python -m secondhand.scripts.gui_shot
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from secondhand.service.context import AppContext
from secondhand.ui.gui import SecondhandApp


def _snapshot(root, path: str) -> None:
    root.update_idletasks()
    root.update()
    try:
        from secondhand.scripts.win_capture import capture_window

        width = root.winfo_width()
        height = root.winfo_height()
        capture_window(root.winfo_id(), width, height, path)
    except Exception as exc:  # noqa: BLE001 - 截图失败不阻断主流程
        print(f"截图失败（{path}）：{exc}")


def main() -> None:
    """生成登录页、管理员主界面、统计页三张截图。"""
    import tkinter as tk

    out_dir = Path(__file__).resolve().parents[3] / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_db = Path(tempfile.mkdtemp(prefix="secondhand_shot_")) / "shot.db"
    app = AppContext(tmp_db, seed=True)
    root = tk.Tk()
    gui = SecondhandApp(root, app)
    gui._show_login()
    _snapshot(root, str(out_dir / "gui-01-登录页.png"))
    app.facade.login("admin", "admin123456")
    gui._show_main()
    _snapshot(root, str(out_dir / "gui-02-管理员主界面.png"))
    gui.notebook.select(gui.tabs["stats"])
    gui._refresh_stats()
    _snapshot(root, str(out_dir / "gui-03-统计与日志.png"))
    root.destroy()
    app.close()


if __name__ == "__main__":
    main()
