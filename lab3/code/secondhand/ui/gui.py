# -*- coding: utf-8 -*-
"""tkinter 桌面图形界面：登录/注册 + 按角色分区的功能页签。

GUI 只是 ApplicationFacade 的薄封装：所有业务规则（权限、状态机、
事务、日志）都在服务层，界面只负责输入输出与错误提示。用户端与管理端
共用同一套界面，登录角色决定可见页签（对应实验二“两端共用 controller，
靠角色拦截区分权限”的设计）。
"""

# pylint: disable=too-many-instance-attributes, too-many-public-methods

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, font, messagebox, simpledialog, ttk
from uuid import uuid4

from secondhand.domain.enums import CodePurpose, GoodsStatus, LogAction, ReservationStatus
from secondhand.domain.errors import DomainError

_TITLE = "校园二手交易系统 · 实验三"
_LOG_ACTIONS = [("全部", None)] + [(action.label, action) for action in LogAction]
_BG, _INK, _MUTED = "#F5F6F8", "#1F2329", "#5A6169"
_ACCENT, _ACCENT_TEXT = "#FF6B35", "#351B12"


def _configure_theme(root: tk.Tk) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    available = font.families(root)
    family = next((name for name in ("Microsoft YaHei", "Noto Sans CJK SC")
                   if name in available), font.nametofont("TkDefaultFont").actual("family"))
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        font.nametofont(name).configure(family=family, size=10)
    style.configure(".", font="TkDefaultFont", background=_BG, foreground=_INK)
    style.configure("Title.TLabel", font=(family, 21, "bold"))
    style.configure("Section.TLabel", font=(family, 13, "bold"))
    style.configure("Muted.TLabel", foreground=_MUTED)
    style.configure("Error.TLabel", foreground="#A12638")
    style.configure("TButton", padding=(12, 7), bordercolor="#CED3DB",
                    background="#FFFFFF", lightcolor="#FFFFFF", darkcolor="#FFFFFF")
    style.map("TButton", background=[("disabled", "#E9EBEF"), ("active", "#FFF7F2")])
    style.configure("Accent.TButton", background=_ACCENT, foreground=_ACCENT_TEXT)
    style.map("Accent.TButton", background=[
        ("disabled", "#E9EBEF"), ("active", "#FF8B63"), ("!disabled", _ACCENT),
    ])
    style.configure("TNotebook", borderwidth=0, tabmargins=(0, 0, 0, 8))
    style.configure("TNotebook.Tab", padding=(15, 9))
    style.map("TNotebook.Tab", background=[("selected", "#FFE4D8")],
              foreground=[("selected", _ACCENT_TEXT)])
    style.configure("Treeview", rowheight=34, background="white", fieldbackground="white",
                    bordercolor="#E1E4EA", lightcolor="#E1E4EA", darkcolor="#E1E4EA")
    style.configure("Treeview.Heading", padding=(8, 7), font="TkHeadingFont",
                    background="#EDF0F4", bordercolor="#E1E4EA",
                    lightcolor="#EDF0F4", darkcolor="#EDF0F4")
    style.map("Treeview", background=[("selected", "#FFE4D8")],
              foreground=[("selected", _INK)])
    root.configure(background=_BG)


class SecondhandApp:
    """主窗口：登录页与登录后的功能页签。"""

    def __init__(self, root: tk.Tk, app):
        self.root = root
        self.app = app
        self.facade = app.facade
        _configure_theme(root)
        root.title(_TITLE)
        root.geometry("1080x720")
        root.minsize(800, 580)
        self.notebook: ttk.Notebook | None = None
        self.tabs: dict[str, ttk.Frame] = {}
        self._refresh_handlers: dict[int, object] = {}
        self._show_main()

    # ------------------------------------------------------------------ 工具

    def _clear(self) -> None:
        for child in self.root.winfo_children():
            child.destroy()
        self.tabs.clear()
        self._refresh_handlers.clear()

    def _run(self, action, success: str | None = None) -> bool:
        """执行 facade 调用：失败弹错误框并返回 False。"""
        try:
            result = action()
            if success:
                messagebox.showinfo("成功", success)
            return result is not False
        except DomainError as exc:
            messagebox.showerror("操作失败", str(exc))
            return False

    def _tree(self, parent, columns: tuple[str, ...], headings: tuple[str, ...],
              widths: tuple[int, ...], *, height: int = 10) -> ttk.Treeview:
        container = ttk.Frame(parent)
        container.pack(fill="both", expand=True, padx=6, pady=4)
        tree = ttk.Treeview(container, columns=columns, show="headings",
                            selectmode="browse", height=height)
        vertical = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        for column, heading, width in zip(columns, headings, widths):
            tree.heading(column, text=heading)
            tree.column(column, width=width, minwidth=width, anchor="w")
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        return tree

    def _logout(self) -> None:
        self.facade.logout()
        self._show_main()

    # ------------------------------------------------------------------ 登录

    def _show_login(self, goods_id: int | None = None) -> None:  # pylint: disable=too-many-locals
        self._clear()
        frame = ttk.Frame(self.root, padding=40)
        frame.pack(expand=True)
        ttk.Label(frame, text="校园二手交易系统", style="Title.TLabel").pack()
        auth_tabs = ttk.Notebook(frame)
        auth_tabs.pack(fill="x", pady=18)

        form = ttk.Frame(auth_tabs, padding=18)
        auth_tabs.add(form, text="登录")
        ttk.Label(form, text="用户名").grid(row=0, column=0, sticky="e", pady=3)
        username = ttk.Entry(form, width=24)
        username.grid(row=0, column=1, pady=3)
        ttk.Label(form, text="密码").grid(row=1, column=0, sticky="e", pady=3)
        password = ttk.Entry(form, width=24, show="*")
        password.grid(row=1, column=1, pady=3)

        def open_market() -> None:
            self._show_main()
            if goods_id is not None:
                self._open_goods_detail(goods_id)

        def do_login() -> None:
            if self._run(lambda: self.facade.login(username.get(), password.get())):
                open_market()

        ttk.Button(form, text="登录", command=do_login, style="Accent.TButton").grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=8
        )
        ttk.Label(form, text="连续 5 次密码错误将锁定账号 10 分钟",
                  style="Muted.TLabel").grid(row=3, column=0, columnspan=2, pady=(4, 0))
        password.bind("<Return>", lambda _event: do_login())
        username.focus_set()

        register = ttk.Frame(auth_tabs, padding=18)
        auth_tabs.add(register, text="注册")
        fields: dict[str, ttk.Entry] = {}
        for index, (key, label, show) in enumerate(
            (("username", "用户名", ""), ("password", "密码", "*"),
             ("phone", "手机号", ""), ("code", "验证码", ""))
        ):
            ttk.Label(register, text=label).grid(row=index, column=0, sticky="e", pady=2)
            entry = ttk.Entry(register, width=26, show=show)
            entry.grid(row=index, column=1, pady=2)
            fields[key] = entry
        code_hint = ttk.Label(register, text="", foreground="#666666")
        code_hint.grid(row=5, column=0, columnspan=2)

        def send_code() -> None:
            def action():
                code = self.facade.send_code(fields["phone"].get(), CodePurpose.REGISTER)
                code_hint.config(text=f"[Mock 短信] 验证码：{code}（课程环境演示）")
                return code

            self._run(action)

        def do_register() -> None:
            def action():
                return self.facade.register(
                    fields["username"].get(), fields["password"].get(),
                    fields["phone"].get(), fields["code"].get(),
                )

            if self._run(action):
                open_market()

        ttk.Button(register, text="发送验证码", command=send_code).grid(
            row=4, column=0, pady=4
        )
        ttk.Button(register, text="注册", command=do_register, style="Accent.TButton").grid(
            row=4, column=1, sticky="ew", padx=(8, 0), pady=4
        )
        ttk.Label(register, text="验证后的手机号将作为默认联系方式。",
                  style="Muted.TLabel").grid(row=6, column=0, columnspan=2)
        ttk.Button(frame, text="返回商品市场", command=open_market).pack(anchor="w")

    # ------------------------------------------------------------------ 主界面

    def _show_main(self) -> None:
        self._clear()
        user = self.facade.current_user
        top = ttk.Frame(self.root, padding=(20, 18))
        top.pack(fill="x")
        ttk.Label(top, text="校园二手交易", style="Title.TLabel").pack(side="left")
        if user is None:
            ttk.Button(top, text="登录 / 注册", style="Accent.TButton",
                       command=self._show_login).pack(side="right")
        else:
            ttk.Button(top, text="退出登录", command=self._logout).pack(side="right")
            ttk.Label(top, text=f"{user.username} · {user.role.label}",
                      style="Muted.TLabel").pack(side="right", padx=12)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        if self.facade.is_admin:
            self._add_tab("audit", "审核台", self._build_audit_tab)
            self._add_tab("categories", "分类管理", self._build_category_tab)
            self._add_tab("stats", "统计与日志", self._build_stats_tab)
        self._add_tab("market", "浏览商品", self._build_market_tab)
        if user is not None:
            if not user.is_admin:
                self._add_tab("reservations", "我的预约", self._build_my_reservations_tab)
                self._add_tab("goods", "我的商品", self._build_my_goods_tab)
                self._add_tab("received", "收到的预约", self._build_received_tab)
            self._add_tab("profile", "个人中心", self._build_profile_tab)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self._refresh_current()

    def _add_tab(self, key: str, title: str, builder) -> None:
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text=title)
        self.tabs[key] = frame
        builder(frame)
        index = self.notebook.index("end") - 1
        suffix = {"reservations": "my_reservations", "goods": "my_goods"}.get(key, key)
        refresh = f"_refresh_{suffix}"
        self._refresh_handlers[index] = getattr(self, refresh, None)

    def _on_tab_changed(self, _event) -> None:
        self._refresh_current()

    def _refresh_current(self) -> None:
        refresh = self._refresh_handlers.get(self.notebook.index(self.notebook.select()))
        if refresh:
            refresh()

    # ------------------------------------------------------------------ 浏览商品

    def _build_market_tab(self, frame: ttk.Frame) -> None:
        ttk.Label(frame, text="商品市场", style="Section.TLabel").pack(
            anchor="w", padx=6, pady=(12, 2)
        )
        controls = ttk.Frame(frame)
        controls.pack(fill="x", padx=6, pady=8)
        ttk.Label(controls, text="关键词").pack(side="left")
        self.search_keyword = ttk.Entry(controls, width=14)
        self.search_keyword.pack(side="left", padx=4)
        self.search_keyword.bind("<Return>", lambda _event: self._refresh_market())
        ttk.Label(controls, text="分类").pack(side="left")
        self.search_category = ttk.Combobox(controls, state="readonly", width=9)
        self.search_category.pack(side="left", padx=4)
        self.search_category.set("全部")
        ttk.Label(controls, text="价格").pack(side="left")
        self.search_min = ttk.Entry(controls, width=7)
        self.search_min.pack(side="left", padx=2)
        ttk.Label(controls, text="~").pack(side="left")
        self.search_max = ttk.Entry(controls, width=7)
        self.search_max.pack(side="left", padx=2)
        self.market_statuses = {"可预约": GoodsStatus.PUBLISHED}
        if self.facade.is_admin:
            self.market_statuses = {status.label: status for status in GoodsStatus}
        elif self.facade.current_user is not None:
            self.market_statuses["可加入候补"] = GoodsStatus.RESERVED
        self.search_status = ttk.Combobox(controls, state="readonly", width=11,
                                          values=list(self.market_statuses))
        self.search_status.set(GoodsStatus.PUBLISHED.label if self.facade.is_admin else "可预约")
        self.search_status.bind("<<ComboboxSelected>>", lambda _event: self._refresh_market())
        self.search_status.pack(side="left", padx=4)
        ttk.Button(controls, text="查询", command=self._refresh_market,
                   style="Accent.TButton").pack(side="left")

        footer = ttk.Frame(frame, padding=(6, 8))
        footer.pack(side="bottom", fill="x")
        self.market_feedback = tk.StringVar()
        ttk.Label(footer, textvariable=self.market_feedback, style="Muted.TLabel").pack(side="left")
        detail_button = ttk.Button(footer, text="查看详情", command=self._open_goods_detail)
        detail_button.pack(side="right")
        detail_button.state(["disabled"])

        self.market_tree = self._tree(
            frame,
            ("id", "status", "title", "price", "category", "seller", "credit"),
            ("编号", "状态", "标题", "价格(元)", "分类", "卖家", "评分"),
            (56, 90, 280, 80, 100, 110, 60),
        )
        self.market_tree.bind("<<TreeviewSelect>>", lambda _event: detail_button.state(
            ["!disabled"] if self.market_tree.selection() else ["disabled"]
        ))
        self.market_tree.bind("<Double-1>", lambda event: self._open_goods_detail()
                              if self.market_tree.identify_row(event.y) else None)
        self.market_tree.bind("<Return>", lambda _event: self._open_goods_detail())

    def _refresh_market(self) -> None:
        if not hasattr(self, "market_tree"):
            return
        status = self.market_statuses[self.search_status.get()]
        categories = self.facade.list_categories()
        self.search_category["values"] = ["全部"] + [c["name"] for c in categories]
        category_name = self.search_category.get()
        category_id = next(
            (c["id"] for c in categories if c["name"] == category_name), None
        )
        try:
            goods_list = self.facade.search(
                self.search_keyword.get(), category_id,
                self.search_min.get(), self.search_max.get(), status,
            )
        except DomainError as exc:
            self.market_feedback.set(str(exc))
            return
        self.market_tree.delete(*self.market_tree.get_children())
        for goods in goods_list:
            self.market_tree.insert(
                "", "end",
                values=(goods["id"], goods["status_label"], goods["title"],
                        goods["price_text"], goods["category_name"],
                        goods["seller_name"], goods["seller_credit_text"]),
            )
        self.market_feedback.set(f"找到 {len(goods_list)} 件商品" if goods_list
                                 else "没有符合条件的商品")

    def _open_goods_detail(self, goods_id: int | None = None) -> None:
        if goods_id is None:
            selection = self.market_tree.selection()
            if not selection:
                return
            goods_id = int(self.market_tree.item(selection[0], "values")[0])
        try:
            detail = self.facade.goods_detail(goods_id)
        except DomainError as exc:
            messagebox.showerror("无法查看", str(exc))
            return
        GoodsDetailDialog(self.root, self, detail)

    def _open_reservation(self, reservation_id: int) -> None:
        self.notebook.select(self.tabs["reservations"])
        self._refresh_my_reservations()
        row = str(reservation_id)
        if self.my_res_tree.exists(row):
            self.my_res_tree.selection_set(row)
            self.my_res_tree.see(row)

    # ------------------------------------------------------------------ 我的预约

    def _build_my_reservations_tab(self, frame: ttk.Frame) -> None:
        self.my_res_tree = self._build_reservation_tab(
            frame, self._refresh_my_reservations, "卖家", (
                ("取消预约", self._cancel_selected, "waiting_confirm"),
                ("确认交易完成", self._complete_selected, "confirmed"),
            )
        )

    def _refresh_my_reservations(self) -> None:
        self._show_reservations(self.my_res_tree, self.facade.my_reservations(), "seller_name")

    def _build_reservation_tab(self, frame, refresh, party, actions):
        toolbar = ttk.Frame(frame, padding=(6, 10))
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="刷新", command=refresh).pack(side="left", padx=(0, 6))
        tree = self._tree(
            frame, ("id", "goods", "party", "status", "position"),
            ("预约号", "商品", party, "状态", "候补顺位"), (70, 245, 110, 120, 85),
        )
        self._bind_row_actions(tree, toolbar, (
            *actions, ("查看联系方式", self._contact_selected, "contact"),
            ("评价", self._review_selected, "review"),
        ))
        return tree

    @staticmethod
    def _bind_row_actions(tree, toolbar, actions) -> None:
        buttons = []
        for label, handler, tags in actions:
            button = ttk.Button(toolbar, text=label, command=handler)
            button.pack(side="left", padx=(0, 6))
            buttons.append((button, set(tags.split())))

        def update(_event=None):
            row = tree.selection()
            row_tags = set(tree.item(row[0], "tags")) if row else set()
            for button, tags in buttons:
                button.state(["!disabled"] if tags & row_tags else ["disabled"])

        tree.bind("<<TreeviewSelect>>", update)
        update()

    @staticmethod
    def _show_reservations(tree, rows, party_key) -> None:
        selected = tree.selection()
        tree.delete(*tree.get_children())
        for row in rows:
            tags = [row["status"]]
            if row["contact_visible"]:
                tags.append("contact")
            if row["status"] == ReservationStatus.COMPLETED.value and not row["has_reviewed"]:
                tags.append("review")
            tree.insert("", "end", iid=str(row["id"]), tags=tags, values=(
                row["id"], row["goods_title"], row[party_key], row["status_label"],
                row["position"] if row["position"] is not None else "—",
            ))
        if selected and tree.exists(selected[0]):
            tree.selection_set(selected[0])

    def _selected_reservation_id(self, tree) -> int | None:
        selection = tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条预约")
            return None
        return int(tree.item(selection[0], "values")[0])

    def _active_reservation_tree(self):
        """返回当前页签对应的预约列表（我的预约或收到的预约）。"""
        if self.notebook.select() == str(self.tabs.get("received")):
            return self.received_tree
        return self.my_res_tree

    def _cancel_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self.my_res_tree)
        if reservation_id is not None and self._run(
            lambda: self.facade.cancel_reservation(reservation_id), "操作成功"
        ):
            self._refresh_my_reservations()

    def _complete_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self.my_res_tree)
        if reservation_id is not None and not messagebox.askyesno(
            "确认交易完成", "确认已收到商品？完成后将关闭联系方式，交易状态不能再修改。",
            parent=self.root,
        ):
            return
        if reservation_id is not None and self._run(
            lambda: self.facade.complete_reservation(reservation_id), "交易完成"
        ):
            self._refresh_my_reservations()

    def _review_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self._active_reservation_tree())
        if reservation_id is None:
            return
        score = simpledialog.askinteger(
            "评价", "请输入评分（1～5 的整数）：", minvalue=1, maxvalue=5
        )
        if score is None:
            return
        comment = simpledialog.askstring("评价", "评价内容（可选）：")
        if comment is None:
            return
        if self._run(lambda: self.facade.review(reservation_id, score, comment),
                     "评价成功"):
            self._refresh_current()

    def _contact_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self._active_reservation_tree())
        if reservation_id is None:
            return
        try:
            contact = self.facade.contact_of(reservation_id)
            extra = (
                f"\n其他联系方式：{contact['extra_contact']}"
                if contact["extra_contact"]
                else ""
            )
            messagebox.showinfo(
                "对方联系方式",
                f"{contact['side']}手机号：{contact['phone']}{extra}",
            )
        except DomainError as exc:
            messagebox.showerror("不可见", str(exc))

    # ------------------------------------------------------------------ 我的商品

    def _build_my_goods_tab(self, frame: ttk.Frame) -> None:
        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=4)
        ttk.Button(actions, text="刷新",
                   command=self._refresh_my_goods).pack(side="left")
        ttk.Button(actions, text="发布商品", style="Accent.TButton",
                   command=self._new_draft).pack(side="left", padx=4)
        self.my_goods_tree = self._tree(
            frame,
            ("id", "status", "title", "price", "category", "reason"),
            ("编号", "状态", "标题", "价格(元)", "分类", "驳回/违规原因"),
            (56, 90, 280, 80, 100, 200),
        )
        self._bind_row_actions(self.my_goods_tree, actions, (
            ("编辑", self._edit_selected_goods, "draft published"),
            ("提交审核", self._submit_selected, "draft"),
            ("撤回", self._withdraw_selected, "pending"),
            ("下架", self._offshelf_selected, "published"),
        ))

    def _refresh_my_goods(self) -> None:
        if not hasattr(self, "my_goods_tree"):
            return
        for item in self.my_goods_tree.get_children():
            self.my_goods_tree.delete(item)
        for goods in self.facade.my_goods():
            self.my_goods_tree.insert(
                "", "end",
                tags=(goods["status"],),
                values=(goods["id"], goods["status_label"], goods["title"],
                        goods["price_text"], goods["category_name"],
                        goods["reject_reason"] or goods["violation_reason"] or ""),
            )

    def _selected_goods_id(self) -> int | None:
        selection = self.my_goods_tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一件商品")
            return None
        return int(self.my_goods_tree.item(selection[0], "values")[0])

    def _new_draft(self) -> None:
        GoodsEditDialog(self.root, self, goods_id=None, detail=None)

    def _edit_selected_goods(self) -> None:
        goods_id = self._selected_goods_id()
        if goods_id is None:
            return
        try:
            detail = self.facade.goods_detail(goods_id)
        except DomainError as exc:
            messagebox.showerror("无法编辑", str(exc))
            return
        if detail["status"] not in ("draft", "published"):
            messagebox.showinfo("提示", f"当前状态「{detail['status_label']}」不能编辑")
            return
        GoodsEditDialog(self.root, self, goods_id=goods_id, detail=detail)

    def _submit_selected(self) -> None:
        goods_id = self._selected_goods_id()
        if goods_id is not None and self._run(
            lambda: self.facade.submit_for_review(goods_id), "已提交审核"
        ):
            self._refresh_my_goods()

    def _withdraw_selected(self) -> None:
        goods_id = self._selected_goods_id()
        if goods_id is not None and self._run(
            lambda: self.facade.withdraw(goods_id), "已撤回为草稿"
        ):
            self._refresh_my_goods()

    def _offshelf_selected(self) -> None:
        goods_id = self._selected_goods_id()
        if goods_id is not None and self._run(
            lambda: self.facade.off_shelf(goods_id), "已下架"
        ):
            self._refresh_my_goods()

    # ------------------------------------------------------------------ 收到的预约

    def _build_received_tab(self, frame: ttk.Frame) -> None:
        self.received_tree = self._build_reservation_tab(
            frame, self._refresh_received, "买家", (
                ("确认预约", self._confirm_selected, "waiting_confirm"),
                ("拒绝预约", self._refuse_selected, "waiting_confirm"),
                ("取消预约", self._seller_cancel_selected, "confirmed"),
            )
        )

    def _refresh_received(self) -> None:
        self._show_reservations(
            self.received_tree, self.facade.received_reservations(), "buyer_name"
        )

    def _confirm_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self.received_tree)
        if reservation_id is None:
            return
        extra = simpledialog.askstring("确认预约", "另填联系方式（可选）：", parent=self.root)
        if extra is None:
            return
        if self._run(
            lambda: self.facade.confirm_reservation(reservation_id, extra),
            "已确认预约",
        ):
            self._refresh_received()

    def _refuse_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self.received_tree)
        if reservation_id is None:
            return
        if self._run(lambda: self.facade.refuse_reservation(reservation_id),
                     "已拒绝"):
            self._refresh_received()

    def _seller_cancel_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self.received_tree)
        if reservation_id is not None and messagebox.askyesno(
            "取消预约", "确认取消这笔已确认的预约？如有候补，将自动递补。", parent=self.root,
        ) and self._run(lambda: self.facade.cancel_reservation(reservation_id), "已取消预约"):
            self._refresh_received()

    # ------------------------------------------------------------------ 审核台

    def _build_audit_tab(self, frame: ttk.Frame) -> None:
        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=4)
        ttk.Button(actions, text="刷新", command=self._refresh_audit).pack(side="left")
        self.audit_tree = self._tree(
            frame,
            ("id", "status", "title", "price", "seller", "category"),
            ("编号", "状态", "标题", "价格(元)", "卖家", "分类"),
            (56, 90, 300, 80, 120, 100),
        )
        self._bind_row_actions(self.audit_tree, actions, (
            ("查看详情", self._open_audit_detail, "pending published reserved"),
            ("通过", self._approve_selected, "pending"),
            ("驳回", self._reject_selected, "pending"),
            ("违规下架", self._violate_selected, "published reserved"),
            ("调整分类", self._adjust_selected, "published"),
        ))
        self.audit_tree.bind("<Double-1>", lambda event: self._open_audit_detail()
                             if self.audit_tree.identify_row(event.y) else None)

    def _refresh_audit(self) -> None:
        if not hasattr(self, "audit_tree"):
            return
        for item in self.audit_tree.get_children():
            self.audit_tree.delete(item)
        goods_list = []
        for status in (GoodsStatus.PENDING, GoodsStatus.PUBLISHED, GoodsStatus.RESERVED):
            goods_list.extend(self.facade.search(status=status))
        for goods in goods_list:
            self.audit_tree.insert(
                "", "end",
                tags=(goods["status"],),
                values=(goods["id"], goods["status_label"], goods["title"],
                        goods["price_text"], goods["seller_name"],
                        goods["category_name"]),
            )

    def _selected_audit_id(self) -> int | None:
        selection = self.audit_tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一件商品")
            return None
        return int(self.audit_tree.item(selection[0], "values")[0])

    def _approve_selected(self) -> None:
        goods_id = self._selected_audit_id()
        if goods_id is not None and self._run(
            lambda: self.facade.approve(goods_id), "审核通过"
        ):
            self._refresh_audit()

    def _open_audit_detail(self) -> None:
        goods_id = self._selected_audit_id()
        if goods_id is not None:
            self._open_goods_detail(goods_id)

    def _reject_selected(self) -> None:
        goods_id = self._selected_audit_id()
        if goods_id is None:
            return
        reason = simpledialog.askstring("驳回", "请输入驳回原因（必填）：", parent=self.root)
        if reason is None:
            return
        if self._run(lambda: self.facade.reject(goods_id, reason), "已驳回"):
            self._refresh_audit()

    def _violate_selected(self) -> None:
        goods_id = self._selected_audit_id()
        if goods_id is None:
            return
        reason = simpledialog.askstring("违规下架", "请输入违规原因（必填）：", parent=self.root)
        if reason is None:
            return
        if self._run(lambda: self.facade.violate(goods_id, reason), "已违规下架"):
            self._refresh_audit()

    def _adjust_selected(self) -> None:
        goods_id = self._selected_audit_id()
        if goods_id is None:
            return
        categories = self.facade.list_categories(enabled_only=True)
        names = [f"{c['id']} {c['name']}" for c in categories]
        picked = simpledialog.askstring(
            "调整分类", "选择目标分类：\n" + "\n".join(names) + "\n输入分类ID："
        )
        if not picked:
            return
        try:
            category_id = int(picked.strip())
        except ValueError:
            messagebox.showerror("输入错误", "请输入数字分类ID")
            return
        if self._run(
            lambda: self.facade.adjust_category(goods_id, category_id),
            "已调整分类，商品回到待审核",
        ):
            self._refresh_audit()

    # ------------------------------------------------------------------ 分类管理

    def _build_category_tab(self, frame: ttk.Frame) -> None:
        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=4)
        ttk.Button(actions, text="刷新",
                   command=self._refresh_categories).pack(side="left")
        ttk.Button(actions, text="新增",
                   command=self._add_category).pack(side="left", padx=4)
        ttk.Button(actions, text="改名",
                   command=self._rename_category).pack(side="left")
        ttk.Button(actions, text="停用/启用",
                   command=self._toggle_category).pack(side="left", padx=4)
        self.category_tree = self._tree(
            frame,
            ("id", "name", "enabled", "sort"),
            ("编号", "名称", "状态", "排序"),
            (70, 220, 100, 70),
        )

    def _refresh_categories(self) -> None:
        if not hasattr(self, "category_tree"):
            return
        for item in self.category_tree.get_children():
            self.category_tree.delete(item)
        for category in self.facade.list_categories():
            self.category_tree.insert(
                "", "end",
                values=(category["id"], category["name"],
                        "启用" if category["enabled"] else "停用",
                        category["sort_no"]),
            )

    def _selected_category_id(self) -> int | None:
        selection = self.category_tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一个分类")
            return None
        return int(self.category_tree.item(selection[0], "values")[0])

    def _add_category(self) -> None:
        name = simpledialog.askstring("新增分类", "分类名称：") or ""
        if self._run(lambda: self.facade.add_category(name), "已新增"):
            self._refresh_categories()

    def _rename_category(self) -> None:
        category_id = self._selected_category_id()
        if category_id is None:
            return
        name = simpledialog.askstring("改名", "新名称：") or ""
        if self._run(lambda: self.facade.rename_category(category_id, name), "已改名"):
            self._refresh_categories()

    def _toggle_category(self) -> None:
        category_id = self._selected_category_id()
        if category_id is None:
            return
        values = self.category_tree.item(
            self.category_tree.selection()[0], "values"
        )
        enabled = values[2] == "停用"  # 当前停用 → 点击后启用
        if self._run(
            lambda: self.facade.set_category_enabled(category_id, enabled),
            "已更新",
        ):
            self._refresh_categories()

    # ------------------------------------------------------------------ 统计与日志

    def _build_stats_tab(self, frame: ttk.Frame) -> None:
        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=4)
        ttk.Button(controls, text="刷新",
                   command=self._refresh_stats).pack(side="left")
        ttk.Label(controls, text="日志类型").pack(side="left", padx=8)
        self.log_action = ttk.Combobox(
            controls, state="readonly", width=14,
            values=[label for label, _action in _LOG_ACTIONS],
        )
        self.log_action.current(0)
        self.log_action.pack(side="left")
        ttk.Button(controls, text="查询日志",
                   command=self._refresh_logs).pack(side="left", padx=6)
        filters = ttk.Frame(frame, padding=(6, 2))
        filters.pack(fill="x")
        self.log_filters = {}
        for key, label, width in (
            ("operator_id", "操作者编号", 7), ("start", "起始时间", 18), ("end", "结束时间", 18),
        ):
            ttk.Label(filters, text=label).pack(side="left")
            field = ttk.Entry(filters, width=width)
            field.pack(side="left", padx=(4, 10))
            field.bind("<Return>", lambda _event: self._refresh_logs())
            self.log_filters[key] = field
        ttk.Label(filters, text="YYYY-MM-DD 或 ISO 日期时间",
                  style="Muted.TLabel").pack(side="left")
        self.log_feedback = ttk.Label(frame, style="Muted.TLabel")
        self.log_feedback.pack(anchor="w", padx=6)
        stats_frame = ttk.LabelFrame(frame, text="分类统计（已发布 / 近30天完成）")
        stats_frame.pack(fill="x", padx=6, pady=4)
        self.stats_tree = self._tree(
            stats_frame,
            ("category", "published", "completed"),
            ("分类", "已发布", "近30天完成"),
            (220, 120, 120),
            height=3,
        )
        log_frame = ttk.LabelFrame(frame, text="操作日志")
        log_frame.pack(fill="both", expand=True, padx=6, pady=4)
        self.log_tree = self._tree(
            log_frame,
            ("time", "operator", "action", "target", "result", "reason"),
            ("时间", "操作者", "操作", "对象", "结果", "失败原因"),
            (150, 70, 100, 120, 60, 200),
        )

    def _refresh_stats(self) -> None:
        if not hasattr(self, "stats_tree"):
            return
        for item in self.stats_tree.get_children():
            self.stats_tree.delete(item)
        for row in self.facade.stats():
            self.stats_tree.insert(
                "", "end",
                values=(row["category"], row["published"], row["completed_30d"]),
            )
        self._refresh_logs()

    def _refresh_logs(self) -> None:
        if not hasattr(self, "log_tree"):
            return
        label = self.log_action.get()
        action = next((a for l, a in _LOG_ACTIONS if l == label), None)
        fields = {key: field.get().strip() for key, field in self.log_filters.items()}
        try:
            operator_id = int(fields["operator_id"]) if fields["operator_id"] else None
        except ValueError:
            self.log_feedback.configure(text="操作者编号请输入整数。")
            return
        start, end = fields["start"], fields["end"]
        if len(end) == 10:
            end += "T23:59:59"
        try:
            logs = self.facade.query_logs(action=action, operator_id=operator_id,
                                          start=start, end=end)
        except DomainError as exc:
            self.log_feedback.configure(text=str(exc))
            return
        self.log_tree.delete(*self.log_tree.get_children())
        self.log_feedback.configure(text=f"共 {len(logs)} 条日志")
        for log in logs:
            self.log_tree.insert(
                "", "end",
                values=(log["time"], log["operator_id"], log["action"],
                        f"{log['target_type']}#{log['target_id']}",
                        log["result"], log["fail_reason"]),
            )

    # ------------------------------------------------------------------ 个人中心

    def _build_profile_tab(self, frame: ttk.Frame) -> None:
        panel = ttk.Frame(frame, padding=16)
        panel.pack(fill="x")
        self.profile_text = ttk.Label(panel, style="Section.TLabel", justify="left")
        self.profile_text.pack(anchor="w", pady=12)
        actions = ttk.Frame(panel)
        actions.pack(anchor="w")
        if not self.facade.is_admin:
            ttk.Button(actions, text="修改手机号",
                       command=self._change_phone).pack(side="left", padx=(0, 6))
            ttk.Button(actions, text="注销账号",
                       command=self._cancel_account).pack(side="left")
            ttk.Label(panel, text="存在未完成预约时不能注销。", style="Muted.TLabel").pack(
                anchor="w", pady=8
            )
        self._refresh_profile()

    def _refresh_profile(self) -> None:
        if not hasattr(self, "profile_text"):
            return
        profile = self.facade.my_profile()
        phone = self.facade.current_user.phone
        masked = f"{phone[:3]} **** {phone[-4:]}" if phone else "未设置"
        self.profile_text.configure(
            text=f"{profile['username']}\n综合评分：{profile['credit_text']}\n手机号：{masked}",
        )

    def _change_phone(self) -> None:
        user = self.facade.current_user
        new_phone = simpledialog.askstring("修改手机号", "新手机号：")
        if not new_phone:
            return
        try:
            old_code = self.facade.send_code(
                user.phone or "", CodePurpose.CHANGE_PHONE_OLD
            )
            new_code = self.facade.send_code(new_phone, CodePurpose.CHANGE_PHONE_NEW)
        except DomainError as exc:
            messagebox.showerror("发送失败", str(exc))
            return
        typed_old = simpledialog.askstring(
            "验证", f"[Mock 短信] 旧号验证码：{old_code}\n请输入旧号验证码："
        )
        typed_new = simpledialog.askstring(
            "验证", f"[Mock 短信] 新号验证码：{new_code}\n请输入新号验证码："
        )
        if typed_old is None or typed_new is None:
            return
        if self._run(
            lambda: self.facade.change_phone(new_phone, typed_old, typed_new),
            "手机号已修改",
        ):
            self._refresh_profile()

    def _cancel_account(self) -> None:
        if not messagebox.askyesno("注销账号", "确认注销？注销后不能恢复。"):
            return
        if self._run(self.facade.cancel_account, "账号已注销"):
            self._logout()


class GoodsDetailDialog:
    """商品详情弹窗：展示详情并提供角色相关的操作按钮。"""

    def __init__(self, root: tk.Tk, owner: SecondhandApp, detail: dict):
        self.owner = owner
        self.detail = detail
        self.window = tk.Toplevel(root)
        self.window.title(f"商品详情 #{detail['id']}")
        self.window.geometry("640x620")
        self.window.minsize(500, 440)
        self.window.transient(root)
        self.window.configure(background=_BG)
        self._build()
        self.window.wait_visibility()
        self.window.grab_set()

    def _build(self) -> None:
        detail = self.detail
        panel = ttk.Frame(self.window, padding=20)
        panel.pack(fill="both", expand=True)
        buttons = ttk.Frame(panel, padding=(0, 12, 0, 0))
        buttons.pack(side="bottom", fill="x")
        ttk.Label(panel, text=detail["title"], style="Title.TLabel",
                  wraplength=460).pack(anchor="w")
        ttk.Label(panel, text=f"￥{detail['price_text']}   ·   {detail['status_label']}"
                              f"   ·   {detail['category_name']}",
                  style="Section.TLabel").pack(anchor="w", pady=(8, 4))
        ttk.Label(panel, text=f"卖家 {detail['seller_name']}   ·   {detail['seller_credit_text']}",
                  style="Muted.TLabel").pack(anchor="w")
        images = detail.get("images", [])
        if images:
            self._build_images(panel, images)
        ttk.Label(panel, text="商品描述", style="Section.TLabel").pack(anchor="w", pady=(12, 4))
        text = detail["description"] or "卖家未填写描述。"
        if detail["reject_reason"]:
            text += f"\n驳回原因：{detail['reject_reason']}"
        if detail["violation_reason"]:
            text += f"\n违规原因：{detail['violation_reason']}"
        info = tk.Text(panel, height=5, wrap="word", relief="flat", padx=10, pady=8,
                       font="TkTextFont", foreground=_INK)
        info.pack(fill="both", expand=True)
        info.insert("1.0", text)
        info.config(state="disabled")
        ttk.Button(buttons, text="关闭", command=self.window.destroy).pack(side="right")
        user = self.owner.facade.current_user
        if self.owner.facade.is_admin:
            if detail["status"] in ("published", "reserved"):
                ttk.Button(buttons, text="违规下架", command=self._violate).pack(side="left")
            if detail["status"] == "published":
                ttk.Button(buttons, text="调整分类", command=self._adjust).pack(side="left", padx=6)
        elif detail["status"] in ("published", "reserved") and not detail["is_mine"]:
            label = "加入候补" if detail["status"] == "reserved" else "立即预约"
            if user is None:
                ttk.Button(buttons, text="登录后预约", command=self._sign_in,
                           style="Accent.TButton").pack(side="left")
            else:
                ttk.Button(buttons, text=label, command=self._reserve,
                           style="Accent.TButton").pack(side="left")

    def _build_images(self, panel, images) -> None:
        gallery = ttk.Frame(panel, padding=(0, 8))
        gallery.pack(fill="x")
        preview = ttk.Label(gallery, anchor="center")
        preview.pack(fill="x")
        actions = ttk.Frame(gallery)
        actions.pack(anchor="center", pady=(4, 0))
        counter = ttk.Label(actions, width=8, anchor="center")
        index = 0

        def show(offset=0):
            nonlocal index
            index = (index + offset) % len(images)
            path = images[index]["url"]
            preview.image = _load_preview(preview, path)
            preview.configure(image=preview.image or "",
                              text="" if preview.image else "图片不可预览")
            counter.configure(text=f"{index + 1} / {len(images)}")

        if len(images) > 1:
            ttk.Button(actions, text="上一张", command=lambda: show(-1)).pack(side="left")
        counter.pack(side="left")
        if len(images) > 1:
            ttk.Button(actions, text="下一张", command=lambda: show(1)).pack(side="left")
        show()

    def _sign_in(self) -> None:
        self.window.destroy()
        self.owner._show_login(self.detail["id"])

    def _reserve(self) -> None:
        self.window.destroy()
        ReservationDialog(self.owner, self.detail)

    def _violate(self) -> None:
        reason = simpledialog.askstring("违规下架", "违规原因（必填）：", parent=self.window)
        if reason is None:
            return
        if self.owner._run(
            lambda: self.owner.facade.violate(self.detail["id"], reason),
            "已违规下架",
        ):
            self.window.destroy()
            self.owner._refresh_current()

    def _adjust(self) -> None:
        categories = self.owner.facade.list_categories(enabled_only=True)
        picked = simpledialog.askstring(
            "调整分类",
            "输入目标分类ID：\n"
            + "\n".join(f"{c['id']} {c['name']}" for c in categories),
        )
        if not picked:
            return
        try:
            category_id = int(picked.strip())
        except ValueError:
            messagebox.showerror("输入错误", "请输入数字分类ID")
            return
        if self.owner._run(
            lambda: self.owner.facade.adjust_category(self.detail["id"], category_id),
            "已调整分类，商品回到待审核",
        ):
            self.window.destroy()
            self.owner._refresh_current()


def _load_preview(parent, path):
    """加载限尺寸的预览；基础 Tk 可读 PNG，可选 Pillow 同时支持 JPEG。"""
    try:
        from PIL import Image, ImageTk  # pylint: disable=import-outside-toplevel
    except ImportError:
        try:
            image = tk.PhotoImage(master=parent, file=path)
        except tk.TclError:
            return None
        scale = max((image.width() + 439) // 440, (image.height() + 149) // 150)
        return image.subsample(scale) if scale > 1 else image
    try:
        with Image.open(path) as image:
            image.thumbnail((440, 150))
            return ImageTk.PhotoImage(image, master=parent)
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


class ReservationDialog(simpledialog.Dialog):
    """保留输入，按商品当前状态确认预约或加入候补。"""

    def __init__(self, owner: SecondhandApp, detail: dict):
        self.owner = owner
        self.detail = detail
        self.expected_status = GoodsStatus(detail["status"])
        self.request_id = uuid4().hex
        super().__init__(owner.root, title="确认预约 / 候补")
        if self.result is not None:
            owner._open_reservation(self.result["reservation_id"])

    def body(self, master):
        master.configure(padx=20, pady=14, background=_BG)
        ttk.Label(master, text=self.detail["title"], style="Section.TLabel",
                  wraplength=390).pack(anchor="w")
        ttk.Label(master, text=f"￥{self.detail['price_text']} · {self.detail['seller_name']}",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 12))
        ttk.Label(master, text="默认联系方式（注册手机号）").pack(anchor="w")
        phone = ttk.Entry(master, width=42)
        phone.insert(0, self.owner.facade.current_user.phone or "未设置")
        phone.state(["readonly"])
        phone.pack(fill="x", pady=(4, 8))
        ttk.Label(master, text="其他联系方式（选填）").pack(anchor="w")
        self.extra = ttk.Entry(master, width=42)
        self.extra.pack(fill="x", pady=(4, 8))
        self.feedback = ttk.Label(master, style="Error.TLabel", wraplength=390)
        self.feedback.pack(anchor="w")
        return self.extra

    def buttonbox(self):
        toolbar = ttk.Frame(self, padding=(20, 0, 20, 14))
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="返回", command=self.cancel).pack(side="right")
        self.submit = ttk.Button(toolbar, command=self.ok, style="Accent.TButton")
        self.submit.pack(side="right", padx=8)
        self._label_submit()
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def _label_submit(self):
        self.submit.configure(text="加入候补" if self.expected_status is GoodsStatus.RESERVED
                              else "提交预约")

    def validate(self):
        if self.submit.instate(["disabled"]):
            return False
        try:
            result = self.owner.facade.reserve(
                self.detail["id"], self.extra.get(), request_id=self.request_id,
                expected_status=self.expected_status,
            )
        except DomainError as exc:
            self.feedback.configure(text=str(exc))
            self._sync_status()
            return False
        self.result = result
        messagebox.showinfo("预约结果", result["message"], parent=self)
        return True

    def _sync_status(self):
        try:
            current = GoodsStatus(self.owner.facade.goods_detail(self.detail["id"])["status"])
        except DomainError:
            self.submit.state(["disabled"])
            return
        if current in (GoodsStatus.PUBLISHED, GoodsStatus.RESERVED):
            self.expected_status = current
            self._label_submit()
        else:
            self.submit.state(["disabled"])


class GoodsEditDialog:
    """商品编辑弹窗：新建草稿或编辑草稿/已发布商品。"""

    def __init__(self, root: tk.Tk, owner: SecondhandApp,
                 goods_id: int | None, detail: dict | None):
        self.owner = owner
        self.goods_id = goods_id
        self.detail = detail or {}
        self.image_paths: list[str] = [
            image["url"] for image in self.detail.get("images", [])
        ]
        self.window = tk.Toplevel(root)
        self.window.title("新建草稿" if goods_id is None else f"编辑商品 #{goods_id}")
        self.window.geometry("730x520")
        self.window.transient(root)
        self._build()
        self.window.wait_visibility()
        self.window.grab_set()

    def _build(self) -> None:  # pylint: disable=too-many-locals
        form = ttk.Frame(self.window, padding=10)
        form.pack(fill="x")
        fields: dict[str, ttk.Entry] = {}
        initial = {
            "title": self.detail.get("title", ""),
            "description": self.detail.get("description", ""),
            "price": self.detail.get("price_text", ""),
        }
        for index, (key, label, width) in enumerate(
            (("title", "标题", 48), ("description", "描述", 48),
             ("price", "价格（元）", 16))
        ):
            ttk.Label(form, text=label).grid(row=index, column=0, sticky="e", pady=3)
            entry = ttk.Entry(form, width=width)
            entry.insert(0, initial[key])
            entry.grid(row=index, column=1, pady=3)
            fields[key] = entry
        ttk.Label(form, text="分类").grid(row=3, column=0, sticky="e", pady=3)
        categories = self.owner.facade.list_categories(enabled_only=True)
        self.category_var = tk.StringVar()
        category_box = ttk.Combobox(form, state="readonly", width=22,
                                    textvariable=self.category_var)
        category_box["values"] = [f"{c['id']} {c['name']}" for c in categories]
        current = self.detail.get("category_id")
        for category in categories:
            if category["id"] == current:
                category_box.set(f"{category['id']} {category['name']}")
                break
        category_box.grid(row=3, column=1, pady=3)
        self.category_box = category_box

        ttk.Label(form, text="图片（jpg/png，≤12张，单张≤5MB）").grid(
            row=4, column=0, sticky="ne", pady=3
        )
        image_frame = ttk.Frame(form)
        image_frame.grid(row=4, column=1, sticky="w", pady=3)
        self.image_list = tk.Listbox(image_frame, width=52, height=6)
        self.image_list.pack(side="left")
        for path in self.image_paths:
            self.image_list.insert("end", path)
        image_buttons = ttk.Frame(image_frame)
        image_buttons.pack(side="left", padx=4)
        ttk.Button(image_buttons, text="添加", command=self._add_images).pack(pady=2)
        ttk.Button(image_buttons, text="移除", command=self._remove_image).pack(pady=2)

        buttons = ttk.Frame(self.window)
        buttons.pack(pady=10)
        label = "保存并重新送审" if self.detail.get("status") == "published" else "保存草稿"
        ttk.Button(buttons, text=label, command=lambda: self._save(fields),
                   style="Accent.TButton").pack(
            side="left", padx=6
        )
        if self.detail.get("status") != "published":
            ttk.Button(buttons, text="提交审核", command=lambda: self._save(fields, submit=True)
                       ).pack(side="left", padx=6)
        ttk.Button(buttons, text="取消", command=self.window.destroy).pack(
            side="left", padx=6
        )

    def _add_images(self) -> None:
        paths = filedialog.askopenfilenames(
            title="选择图片", filetypes=[("图片", "*.jpg *.jpeg *.png")]
        )
        for path in paths:
            if path not in self.image_paths:
                self.image_paths.append(path)
                self.image_list.insert("end", path)

    def _remove_image(self) -> None:
        selection = self.image_list.curselection()
        if not selection:
            return
        index = selection[0]
        self.image_list.delete(index)
        self.image_paths.pop(index)

    def _save(self, fields, *, submit=False) -> None:
        category_text = self.category_var.get()
        if not category_text:
            messagebox.showerror("保存失败", "请选择分类")
            return
        category_id = int(category_text.split()[0])

        def save_draft_action():
            draft = self.owner.facade.save_draft(
                fields["title"].get(), fields["description"].get(),
                fields["price"].get(), category_id, self.image_paths,
                self.goods_id,
            )
            self.goods_id = draft["id"]
            if submit:
                try:
                    self.owner.facade.submit_for_review(self.goods_id)
                except DomainError:
                    self.owner._refresh_my_goods()
                    raise

        def modify_action():
            return self.owner.facade.modify_published(
                self.goods_id, fields["title"].get(), fields["description"].get(),
                fields["price"].get(), category_id, self.image_paths,
            )

        if self.detail.get("status") == "published":
            action = modify_action
            success = "已保存修改，商品回到待审核（将重新审核）"
        else:
            action = save_draft_action
            success = "已提交审核" if submit else "草稿已保存"
        if self.owner._run(action, success):
            self.window.destroy()
            self.owner._refresh_my_goods()


def run_gui(app) -> None:
    """启动 tkinter 图形界面。"""
    root = tk.Tk()
    SecondhandApp(root, app)
    root.mainloop()
