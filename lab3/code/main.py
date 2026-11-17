# -*- coding: utf-8 -*-
"""程序入口：校园二手交易系统（软件工程实验三）。

用法（在 code 目录下执行）：:

    python main.py              # 启动 tkinter 图形界面（无图形环境会报错）
    python main.py --mode cli   # 启动命令行界面
    python main.py --mode demo  # 运行一键演示（打印完整业务流转记录）
    python main.py --db 路径    # 指定数据库文件（默认 data/secondhand.db）

环境要求：Python 3.10+，仅使用标准库（sqlite3 / tkinter / unittest）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from secondhand.service.context import AppContext

_DEFAULT_DB = Path(__file__).resolve().parent / "data" / "secondhand.db"


def _build_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="校园二手交易系统（实验三）")
    parser.add_argument(
        "--mode",
        choices=("gui", "cli", "demo"),
        default="gui",
        help="启动模式：gui 图形界面 / cli 命令行 / demo 一键演示（默认 gui）",
    )
    parser.add_argument("--db", type=str, default=str(_DEFAULT_DB), help="数据库文件路径")
    return parser.parse_args()


def main() -> int:
    """入口函数。"""
    args = _build_args()
    if args.db != str(_DEFAULT_DB):
        db_path = Path(args.db)
    else:
        db_path = _DEFAULT_DB
    db_path.parent.mkdir(parents=True, exist_ok=True)
    app = AppContext(db_path, seed=True)
    try:
        if args.mode == "cli":
            from secondhand.ui.console import run_console

            run_console(app)
        elif args.mode == "demo":
            from secondhand.scripts.demo import run_demo

            run_demo(app)
        else:
            from secondhand.ui.gui import run_gui

            run_gui(app)
    finally:
        app.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
