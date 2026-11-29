# -*- coding: utf-8 -*-
"""GUI 主题：实验二《UI 设计规格》设计令牌在 tkinter 上的落地。

色板、状态徽标配色、字体层级全部取自实验二 lab2/UI设计规格.md 第 2~4 节：
主色 #FF6B35、背景 #F5F6F8、分割线 #E9EBEF、文字三级灰度，以及 7 色状态
徽标（成功/警告/危险/信息/完成/中性）。tkinter 无圆角与阴影能力，卡片以
“白底 + 1px 分割线描边”近似实验二的“圆角 12 卡片”，其余令牌一一对应。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

# ------------------------------------------------------------------ 设计令牌
PRIMARY = "#FF6B35"      # 主色：主按钮 / 价格 / 选中态
PRIMARY_DARK = "#E85A2A"  # 主色按下态
PRIMARY_SOFT = "#FFF7F2"  # 主色浅：选中行底色
INK = "#1F2329"           # 文字主色
INK2 = "#5A6169"          # 文字次色
MUTED = "#8A9099"         # 文字弱
BG = "#F5F6F8"            # 页面底色
LINE = "#E9EBEF"          # 分割线 / 描边
CARD = "#FFFFFF"          # 卡片底
PLACEHOLDER = "#B3B8BF"   # 占位 / 禁用文字

OK = "#2E9E5B"
OK_BG = "#E7F6EE"
WARN = "#D98A00"
WARN_BG = "#FFF4E0"
DANGER = "#E5484D"
DANGER_BG = "#FDECEC"
INFO = "#3B82F6"
INFO_BG = "#EAF1FE"
DONE = "#6B5BD2"
DONE_BG = "#EFECFD"
OFF = "#9AA0A6"
OFF_BG = "#F0F1F3"

FONT = "Microsoft YaHei"

# ------------------------------------------------------------------ 状态徽标配色
# 与实验二一致：商品 7 态 / 预约 7 态共用同一套 7 色，不按屏另配。
GOODS_STATUS_COLORS: dict[str, tuple[str, str]] = {
    "draft": (OFF, OFF_BG),
    "pending": (INFO, INFO_BG),
    "published": (OK, OK_BG),
    "reserved": (WARN, WARN_BG),
    "completed": (DONE, DONE_BG),
    "off_shelf": (OFF, OFF_BG),
    "violation_off": (DANGER, DANGER_BG),
}

RESERVATION_STATUS_COLORS: dict[str, tuple[str, str]] = {
    "waiting_confirm": (WARN, WARN_BG),
    "confirmed": (INFO, INFO_BG),
    "completed": (DONE, DONE_BG),
    "cancelled": (OFF, OFF_BG),
    "refused": (OFF, OFF_BG),
    "waitlist": (WARN, WARN_BG),
    "void": (DANGER, DANGER_BG),
}

# ------------------------------------------------------------------ 页签注脚（实验二规格：每屏底部标注需求编号）
REQ_FOOTERS: dict[str, str] = {
    "market": "REQ-002 / 008 / 018 · 访客与买家仅可见已发布商品，评分“无”不显示 0 分",
    "reservations": "REQ-009 / 010 / 011 / 013 / 021 / 024 / 030 / 034 / 035"
                    " · 预约主流程 ≤5 步 / 4 次操作 / 必填 ≤2 项",
    "goods": "REQ-003 / 004 / 006 / 014 / 022 / 027 · 已发布商品修改内容后重新审核",
    "received": "REQ-010 / 011 / 021 / 024 / 030 / 035 · 卖家确认后仅卖家可取消",
    "audit": "REQ-004 / 007 / 029 · 驳回必填原因；管理员不修改价格与描述",
    "categories": "REQ-028 / 029 · 分类只停用不删除；停用不影响已发布商品",
    "stats": "REQ-016 / 017 / 023 · 日志记录成功与失败；保留至 2027-02-01",
    "profile": "REQ-019 / 031 / 032 / 033 · 连续 5 次密码错误锁定 10 分钟",
    "login": "REQ-001 / 019 / 031 · 手机号唯一且为默认联系方式；管理员账号不可注册",
}


def apply_style(root: tk.Tk) -> ttk.Style:
    """按设计令牌配置 ttk 样式，返回 style 供后续扩展。"""
    style = ttk.Style(root)
    style.theme_use("clam")  # clam 支持背景/前景自定义，保证跨主题一致
    style.configure(".", background=BG, foreground=INK, font=(FONT, 10))
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Card2.TFrame", background=PRIMARY_SOFT)

    style.configure(
        "TNotebook", background=BG, borderwidth=0, tabmargins=(6, 8, 6, 0)
    )
    style.configure(
        "TNotebook.Tab", background=LINE, foreground=INK2, padding=(16, 8),
        font=(FONT, 10), borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", CARD)],
        foreground=[("selected", PRIMARY)],
        font=[("selected", (FONT, 10, "bold"))],
    )

    style.configure(
        "Primary.TButton", background=PRIMARY, foreground="#FFFFFF",
        borderwidth=0, padding=(18, 8), font=(FONT, 10, "bold"),
        focusthickness=0,
    )
    style.map(
        "Primary.TButton",
        background=[("active", PRIMARY_DARK), ("pressed", PRIMARY_DARK),
                   ("disabled", OFF_BG)],
        foreground=[("disabled", PLACEHOLDER)],
    )
    style.configure(
        "Secondary.TButton", background=CARD, foreground=INK,
        bordercolor=LINE, borderwidth=1, padding=(14, 6), font=(FONT, 10),
        focusthickness=0,
    )
    style.map(
        "Secondary.TButton",
        background=[("active", PRIMARY_SOFT), ("pressed", PRIMARY_SOFT),
                   ("disabled", OFF_BG)],
        foreground=[("disabled", PLACEHOLDER)],
    )
    style.configure(
        "Danger.TButton", background=DANGER_BG, foreground=DANGER,
        borderwidth=0, padding=(14, 6), font=(FONT, 10), focusthickness=0,
    )
    style.map("Danger.TButton", background=[("active", "#FBD5D5")])
    style.configure(
        "Ok.TButton", background=OK_BG, foreground=OK, borderwidth=0,
        padding=(14, 6), font=(FONT, 10), focusthickness=0,
    )
    style.map("Ok.TButton", background=[("active", "#D3EFDF")])

    style.configure(
        "TEntry", fieldbackground=CARD, bordercolor=LINE, lightcolor=LINE,
        darkcolor=LINE, foreground=INK, padding=6, insertcolor=INK,
        font=(FONT, 10),
    )
    style.map(
        "TEntry",
        bordercolor=[("focus", PRIMARY)],
        lightcolor=[("focus", PRIMARY)],
        darkcolor=[("focus", PRIMARY)],
    )
    style.configure(
        "TCombobox", fieldbackground=CARD, bordercolor=LINE, lightcolor=LINE,
        darkcolor=LINE, background=CARD, foreground=INK, padding=4,
        font=(FONT, 10), arrowcolor=INK2,
    )
    style.map("TCombobox", fieldbackground=[("readonly", CARD)])

    style.configure(
        "Treeview", background=CARD, fieldbackground=CARD, foreground=INK2,
        rowheight=30, borderwidth=0, font=(FONT, 10),
    )
    style.configure(
        "Treeview.Heading", background=BG, foreground=MUTED, font=(FONT, 9),
        relief="flat", borderwidth=0, padding=(6, 8),
    )
    style.map(
        "Treeview",
        background=[("selected", PRIMARY_SOFT)],
        foreground=[("selected", INK)],
    )

    style.configure(
        "TLabelframe", background=CARD, bordercolor=LINE, borderwidth=1,
        relief="solid",
    )
    style.configure(
        "TLabelframe.Label", background=CARD, foreground=INK2,
        font=(FONT, 9, "bold"),
    )
    style.configure("TScrollbar", background=LINE, troughcolor=BG,
                    borderwidth=0, arrowcolor=MUTED)
    style.configure("TLabel", background=BG, foreground=INK, font=(FONT, 10))
    style.configure("Card.TLabel", background=CARD, foreground=INK, font=(FONT, 10))
    style.configure("Caption.TLabel", background=BG, foreground=MUTED, font=(FONT, 9))
    style.configure("CardCaption.TLabel", background=CARD, foreground=MUTED,
                    font=(FONT, 9))
    return style


def card(parent, padding: int = 12) -> tk.Frame:
    """白色卡片容器：白底 + 1px 分割线描边（近似实验二“圆角 12 卡片”）。"""
    frame = tk.Frame(
        parent, bg=CARD, highlightbackground=LINE, highlightthickness=1, bd=0
    )
    frame.pack(fill="x", padx=8, pady=padding // 2)
    inner = tk.Frame(frame, bg=CARD)
    inner.pack(fill="x", padx=12, pady=10)
    return inner


def register_status_tags(tree: ttk.Treeview, mapping: dict[str, tuple[str, str]]) -> None:
    """为状态列注册 7 色徽标样式，调用方以 tag=(f"st_{value}",) 使用。"""
    for key, (foreground, background) in mapping.items():
        tree.tag_configure(
            f"st_{key}", background=background, foreground=foreground,
            font=(FONT, 9, "bold"),
        )


def register_common_tags(tree: ttk.Treeview) -> None:
    """注册价格、联系方式、日志结果等通用标签。"""
    tree.tag_configure("price", foreground=PRIMARY, font=(FONT, 10, "bold"))
    tree.tag_configure("contact_ok", foreground=OK, font=(FONT, 10, "bold"))
    tree.tag_configure("contact_no", foreground=MUTED)
    tree.tag_configure("result_ok", foreground=OK, font=(FONT, 9, "bold"))
    tree.tag_configure("result_fail", foreground=DANGER, font=(FONT, 9, "bold"))


def footer(parent, key: str) -> tk.Label:
    """页签底部注脚：标注该屏对应的需求编号（实验二规格统一约定）。"""
    label = tk.Label(
        parent, text=REQ_FOOTERS.get(key, ""), bg=BG, fg=MUTED,
        font=(FONT, 9), anchor="w",
    )
    label.pack(side="bottom", fill="x", padx=12, pady=(4, 6))
    return label


def header_bar(parent, title: str, right: tk.Widget | None = None) -> tk.Frame:
    """白色顶栏：品牌字（主色）+ 右侧操作区 + 3px 主色强调线。"""
    bar = tk.Frame(parent, bg=CARD)
    bar.pack(fill="x")
    tk.Label(bar, text=" 校园二手交易", bg=CARD, fg=PRIMARY,
             font=(FONT, 13, "bold")).pack(side="left", padx=(12, 0), pady=10)
    tk.Label(bar, text=title, bg=CARD, fg=INK,
             font=(FONT, 12, "bold")).pack(side="left", padx=6, pady=10)
    if right is not None:
        right.pack(side="right", padx=12, pady=8)
    accent = tk.Frame(parent, bg=PRIMARY, height=3)
    accent.pack(fill="x")
    return bar
