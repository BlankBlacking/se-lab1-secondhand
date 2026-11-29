# -*- coding: utf-8 -*-
"""tkinter 桌面图形界面：登录/注册 + 按角色分区的功能页签。

界面外观按实验二《UI 设计规格》的设计令牌实现（见 theme.py）：主色
#FF6B35、白卡片、7 色状态徽标、每屏底部需求注脚。GUI 只是
ApplicationFacade 的薄封装：所有业务规则（权限、状态机、事务、日志）
都在服务层，界面只负责输入输出与错误提示。
"""

# pylint: disable=too-many-instance-attributes, too-many-public-methods

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from secondhand.domain.enums import CodePurpose, GoodsStatus, LogAction
from secondhand.domain.errors import DomainError
from secondhand.ui import theme

_TITLE = "校园二手交易系统 · 实验三"
_STATUS_OPTIONS = [("全部（已发布）", None)] + [
    (status.label, status) for status in GoodsStatus
]
_LOG_ACTIONS = [("全部", None)] + [(action.label, action) for action in LogAction]


class SecondhandApp:
    """主窗口：登录页与登录后的功能页签。"""

    def __init__(self, root: tk.Tk, app):
        self.root = root
        self.app = app
        self.facade = app.facade
        root.title(_TITLE)
        root.geometry("1080x720")
        root.configure(bg=theme.BG)
        theme.apply_style(root)
        self.notebook: ttk.Notebook | None = None
        self.tabs: dict[str, ttk.Frame] = {}
        self._refresh_handlers: dict[int, object] = {}
        self._show_login()

    # ------------------------------------------------------------------ 工具

    def _clear(self) -> None:
        for child in self.root.winfo_children():
            child.destroy()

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
              widths: tuple[int, ...]) -> ttk.Treeview:
        tree = ttk.Treeview(parent, columns=columns, show="headings")
        for column, heading, width in zip(columns, headings, widths):
            tree.heading(column, text=heading)
            tree.column(column, width=width, anchor="w")
        tree.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        return tree

    def _styled_tree(self, parent, columns, headings, widths,
                     status_map: dict[str, tuple[str, str]] | None = None) -> ttk.Treeview:
        """带设计令牌标签的表格：状态徽标 7 色 + 价格/联系方式/结果标签。"""
        tree = self._tree(parent, columns, headings, widths)
        if status_map is not None:
            theme.register_status_tags(tree, status_map)
        theme.register_common_tags(tree)
        return tree

    def _logout(self) -> None:
        self.facade.logout()
        self._clear()
        self._show_login()

    # ------------------------------------------------------------------ 登录

    def _show_login(self) -> None:  # pylint: disable=too-many-locals
        self._clear()
        center = tk.Frame(self.root, bg=theme.BG)
        center.pack(expand=True, fill="both")
        brand = tk.Frame(center, bg=theme.BG)
        brand.pack(pady=(46, 0))
        tk.Label(brand, text="校园二手交易系统", bg=theme.BG, fg=theme.INK,
                 font=(theme.FONT, 20, "bold")).pack()
        tk.Label(brand, text="软件工程实验三 · 桌面演示版（风格对齐实验二界面稿）",
                 bg=theme.BG, fg=theme.MUTED, font=(theme.FONT, 10)).pack(pady=(6, 0))
        tk.Frame(center, bg=theme.PRIMARY, height=3, width=140).pack(pady=(10, 14))

        panel = tk.Frame(center, bg=theme.CARD, highlightbackground=theme.LINE,
                         highlightthickness=1)
        panel.pack(padx=60, pady=4)
        form = tk.Frame(panel, bg=theme.CARD, padx=28, pady=18)
        form.pack()
        ttk.Label(form, text="登录", style="Card.TLabel",
                  font=(theme.FONT, 13, "bold")).grid(row=0, column=0, columnspan=2,
                                                      sticky="w", pady=(0, 8))
        ttk.Label(form, text="用户名", style="Card.TLabel").grid(
            row=1, column=0, sticky="e", pady=4, padx=(0, 8))
        username = ttk.Entry(form, width=26)
        username.grid(row=1, column=1, pady=4)
        ttk.Label(form, text="密码", style="Card.TLabel").grid(
            row=2, column=0, sticky="e", pady=4, padx=(0, 8))
        password = ttk.Entry(form, width=26, show="*")
        password.grid(row=2, column=1, pady=4)

        def do_login() -> None:
            if self._run(lambda: self.facade.login(username.get(), password.get()),
                         "登录成功"):
                self._show_main()

        ttk.Button(form, text="登  录", style="Primary.TButton", width=20,
                   command=do_login).grid(row=3, column=0, columnspan=2, pady=(10, 4))
        ttk.Label(
            form,
            text="默认管理员：admin / admin123456（管理员账号不可通过注册获得）",
            style="CardCaption.TLabel",
        ).grid(row=4, column=0, columnspan=2, pady=(2, 0))

        register = ttk.LabelFrame(
            center, text="注册（手机验证码 · Mock 短信显示在界面上）",
            padding=12, style="TLabelframe",
        )
        register.pack(padx=60, pady=10, fill="x")
        fields: dict[str, ttk.Entry] = {}
        for index, (key, label, show, width) in enumerate(
            (("username", "用户名", "", 18), ("password", "密码", "*", 18),
             ("phone", "手机号", "", 18), ("code", "验证码", "", 18))
        ):
            ttk.Label(register, text=label, style="Card.TLabel").grid(
                row=index // 2, column=(index % 2) * 2, sticky="e", pady=3,
                padx=(8, 6))
            entry = ttk.Entry(register, width=width, show=show)
            entry.grid(row=index // 2, column=(index % 2) * 2 + 1, pady=3)
            fields[key] = entry
        code_hint = ttk.Label(register, text="", style="CardCaption.TLabel")
        code_hint.grid(row=2, column=0, columnspan=4, pady=(4, 0))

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

            if self._run(action, "注册成功，已自动登录"):
                self._show_main()

        buttons = tk.Frame(register, bg=theme.CARD)
        buttons.grid(row=3, column=0, columnspan=4, pady=(8, 0))
        ttk.Button(buttons, text="发送验证码", style="Secondary.TButton",
                   command=send_code).pack(side="left", padx=4)
        ttk.Button(buttons, text="注  册", style="Primary.TButton",
                   command=do_register).pack(side="left", padx=4)

        footer = tk.Label(
            center, text=theme.REQ_FOOTERS["login"], bg=theme.BG, fg=theme.MUTED,
            font=(theme.FONT, 9), anchor="w",
        )
        footer.pack(side="bottom", fill="x", padx=12, pady=10)

    # ------------------------------------------------------------------ 主界面

    def _show_main(self) -> None:
        self._clear()
        user = self.facade.current_user
        right = tk.Frame(self.root, bg=theme.CARD)
        tk.Label(right, text=f"{user.username}", bg=theme.CARD, fg=theme.INK,
                 font=(theme.FONT, 10, "bold")).pack(side="left", padx=6)
        tk.Label(right, text=f"（{user.role.label}）", bg=theme.CARD,
                 fg=theme.MUTED, font=(theme.FONT, 9)).pack(side="left")
        ttk.Button(right, text="退出登录", style="Secondary.TButton",
                   command=self._logout).pack(side="left", padx=8)
        theme.header_bar(self.root, "交易意向管理台", right)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(8, 0))

        self._add_tab("market", "浏览商品", self._build_market_tab)
        self._add_tab("reservations", "我的预约", self._build_my_reservations_tab)
        self._add_tab("goods", "我的商品", self._build_my_goods_tab)
        self._add_tab("received", "收到的预约", self._build_received_tab)
        if user.is_admin:
            self._add_tab("audit", "审核台", self._build_audit_tab)
            self._add_tab("categories", "分类管理", self._build_category_tab)
            self._add_tab("stats", "统计与日志", self._build_stats_tab)
        self._add_tab("profile", "个人中心", self._build_profile_tab)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self._refresh_current()

    def _add_tab(self, key: str, title: str, builder) -> None:
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text=title)
        self.tabs[key] = frame
        builder(frame)
        theme.footer(frame, key)
        index = self.notebook.index("end") - 1
        self._refresh_handlers[index] = getattr(self, f"_refresh_{key}", None)

    def _on_tab_changed(self, _event) -> None:
        self._refresh_current()

    def _refresh_current(self) -> None:
        refresh = self._refresh_handlers.get(self.notebook.index(self.notebook.select()))
        if refresh:
            refresh()

    # ------------------------------------------------------------------ 浏览商品

    def _build_market_tab(self, frame: ttk.Frame) -> None:
        controls = theme.card(frame, padding=10)
        ttk.Label(controls, text="关键词", style="Card.TLabel").pack(side="left")
        self.search_keyword = ttk.Entry(controls, width=16)
        self.search_keyword.pack(side="left", padx=6)
        ttk.Label(controls, text="分类", style="Card.TLabel").pack(side="left")
        self.search_category = ttk.Combobox(controls, state="readonly", width=12)
        self.search_category.pack(side="left", padx=6)
        ttk.Label(controls, text="价格", style="Card.TLabel").pack(side="left")
        self.search_min = ttk.Entry(controls, width=7)
        self.search_min.pack(side="left", padx=(6, 2))
        ttk.Label(controls, text="~", style="Card.TLabel").pack(side="left")
        self.search_max = ttk.Entry(controls, width=7)
        self.search_max.pack(side="left", padx=2)
        self.search_status = ttk.Combobox(
            controls, state="readonly", width=12,
            values=[label for label, _status in _STATUS_OPTIONS],
        )
        self.search_status.current(0)
        self.search_status.pack(side="left", padx=6)
        ttk.Button(controls, text="查询", style="Primary.TButton",
                   command=self._refresh_market).pack(side="left", padx=6)

        self.market_tree = self._styled_tree(
            frame,
            ("id", "status", "title", "price", "category", "seller", "credit"),
            ("编号", "状态", "标题", "价格(元)", "分类", "卖家", "评分"),
            (56, 90, 300, 80, 100, 110, 60),
            status_map=theme.GOODS_STATUS_COLORS,
        )
        self.market_tree.bind("<Double-1>", lambda _e: self._open_goods_detail())

    def _refresh_market(self) -> None:
        if not hasattr(self, "market_tree"):
            return
        for item in self.market_tree.get_children():
            self.market_tree.delete(item)
        status_label = self.search_status.get()
        status = next(
            (s for label, s in _STATUS_OPTIONS if label == status_label), None
        )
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
            messagebox.showerror("查询失败", str(exc))
            return
        for goods in goods_list:
            self.market_tree.insert(
                "", "end",
                values=(goods["id"], goods["status_label"], goods["title"],
                        goods["price_text"], goods["category_name"],
                        goods["seller_name"], goods["seller_credit_text"]),
                tags=(f"st_{goods['status']}", "price"),
            )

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

    # ------------------------------------------------------------------ 我的预约

    def _build_my_reservations_tab(self, frame: ttk.Frame) -> None:
        actions = theme.card(frame, padding=10)
        ttk.Button(actions, text="刷新", style="Secondary.TButton",
                   command=self._refresh_my_reservations).pack(side="left")
        ttk.Button(actions, text="取消预约", style="Danger.TButton",
                   command=self._cancel_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="确认完成", style="Ok.TButton",
                   command=self._complete_selected).pack(side="left")
        ttk.Button(actions, text="评价", style="Secondary.TButton",
                   command=self._review_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="查看对方联系方式", style="Secondary.TButton",
                   command=self._contact_selected).pack(side="left")
        self.my_res_tree = self._styled_tree(
            frame,
            ("id", "goods", "status", "position", "contact"),
            ("预约号", "商品", "状态", "候补顺位", "联系方式"),
            (70, 250, 100, 80, 90),
            status_map=theme.RESERVATION_STATUS_COLORS,
        )

    def _refresh_my_reservations(self) -> None:
        if not hasattr(self, "my_res_tree"):
            return
        for item in self.my_res_tree.get_children():
            self.my_res_tree.delete(item)
        for reservation in self.facade.my_reservations():
            self.my_res_tree.insert(
                "", "end",
                values=(reservation["id"], reservation["goods_title"],
                        reservation["status_label"],
                        reservation["position"] if reservation["position"] is not None
                        else "-",
                        "可见" if reservation["contact_visible"] else "不可见"),
                tags=(f"st_{reservation['status']}",
                      "contact_ok" if reservation["contact_visible"] else "contact_no"),
            )

    def _selected_reservation_id(self, tree) -> int | None:
        selection = tree.selection()
        if not selection:
            messagebox.showinfo("提示", "请先在列表中选择一条预约")
            return None
        return int(tree.item(selection[0], "values")[0])

    def _active_reservation_tree(self):
        """返回当前页签对应的预约列表（我的预约或收到的预约）。"""
        if hasattr(self, "received_tree") and self.notebook.select().startswith(
            self.tabs["received"].winfo_pathname(".")
        ):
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
        comment = simpledialog.askstring("评价", "评价内容（可选）：") or ""
        if self._run(lambda: self.facade.review(reservation_id, score, comment),
                     "评价成功"):
            self._refresh_my_reservations()
            if hasattr(self, "received_tree"):
                self._refresh_received()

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
        actions = theme.card(frame, padding=10)
        ttk.Button(actions, text="刷新", style="Secondary.TButton",
                   command=self._refresh_my_goods).pack(side="left")
        ttk.Button(actions, text="新建草稿", style="Primary.TButton",
                   command=self._new_draft).pack(side="left", padx=6)
        ttk.Button(actions, text="编辑", style="Secondary.TButton",
                   command=self._edit_selected_goods).pack(side="left")
        ttk.Button(actions, text="提交审核", style="Primary.TButton",
                   command=self._submit_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="撤回", style="Secondary.TButton",
                   command=self._withdraw_selected).pack(side="left")
        ttk.Button(actions, text="下架", style="Secondary.TButton",
                   command=self._offshelf_selected).pack(side="left", padx=6)
        self.my_goods_tree = self._styled_tree(
            frame,
            ("id", "status", "title", "price", "category", "reason"),
            ("编号", "状态", "标题", "价格(元)", "分类", "驳回/违规原因"),
            (56, 90, 300, 80, 100, 210),
            status_map=theme.GOODS_STATUS_COLORS,
        )

    def _refresh_my_goods(self) -> None:
        if not hasattr(self, "my_goods_tree"):
            return
        for item in self.my_goods_tree.get_children():
            self.my_goods_tree.delete(item)
        for goods in self.facade.my_goods():
            reason = goods["reject_reason"] or goods["violation_reason"] or ""
            self.my_goods_tree.insert(
                "", "end",
                values=(goods["id"], goods["status_label"], goods["title"],
                        goods["price_text"], goods["category_name"], reason),
                tags=(f"st_{goods['status']}", "price",
                      "result_fail" if reason else ""),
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
        actions = theme.card(frame, padding=10)
        ttk.Button(actions, text="刷新", style="Secondary.TButton",
                   command=self._refresh_received).pack(side="left")
        ttk.Button(actions, text="确认预约", style="Primary.TButton",
                   command=self._confirm_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="拒绝/取消", style="Danger.TButton",
                   command=self._refuse_selected).pack(side="left")
        ttk.Button(actions, text="评价", style="Secondary.TButton",
                   command=self._review_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="查看对方联系方式", style="Secondary.TButton",
                   command=self._contact_selected).pack(side="left")
        self.received_tree = self._styled_tree(
            frame,
            ("id", "goods", "buyer", "status", "contact"),
            ("预约号", "商品", "买家", "状态", "联系方式"),
            (70, 250, 120, 100, 90),
            status_map=theme.RESERVATION_STATUS_COLORS,
        )

    def _refresh_received(self) -> None:
        if not hasattr(self, "received_tree"):
            return
        for item in self.received_tree.get_children():
            self.received_tree.delete(item)
        for reservation in self.facade.received_reservations():
            self.received_tree.insert(
                "", "end",
                values=(reservation["id"], reservation["goods_title"],
                        reservation["buyer_name"], reservation["status_label"],
                        "可见" if reservation["contact_visible"] else "不可见"),
                tags=(f"st_{reservation['status']}",
                      "contact_ok" if reservation["contact_visible"] else "contact_no"),
            )

    def _confirm_selected(self) -> None:
        reservation_id = self._selected_reservation_id(self.received_tree)
        if reservation_id is None:
            return
        extra = simpledialog.askstring("确认预约", "另填联系方式（可选）：") or ""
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

    # ------------------------------------------------------------------ 审核台

    def _build_audit_tab(self, frame: ttk.Frame) -> None:
        actions = theme.card(frame, padding=10)
        ttk.Button(actions, text="刷新", style="Secondary.TButton",
                   command=self._refresh_audit).pack(side="left")
        ttk.Button(actions, text="通过", style="Ok.TButton",
                   command=self._approve_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="驳回", style="Danger.TButton",
                   command=self._reject_selected).pack(side="left")
        ttk.Button(actions, text="违规下架", style="Danger.TButton",
                   command=self._violate_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="调整分类", style="Secondary.TButton",
                   command=self._adjust_selected).pack(side="left")
        self.audit_tree = self._styled_tree(
            frame,
            ("id", "status", "title", "price", "seller", "category"),
            ("编号", "状态", "标题", "价格(元)", "卖家", "分类"),
            (56, 90, 320, 80, 120, 100),
            status_map=theme.GOODS_STATUS_COLORS,
        )

    def _refresh_audit(self) -> None:
        if not hasattr(self, "audit_tree"):
            return
        for item in self.audit_tree.get_children():
            self.audit_tree.delete(item)
        goods_list = []
        for status in (GoodsStatus.PENDING, GoodsStatus.PUBLISHED, GoodsStatus.RESERVED):
            goods_list.extend(self.facade.search(status=status))
        goods_list.sort(key=lambda goods: (goods["status"], goods["id"]))
        for goods in goods_list:
            self.audit_tree.insert(
                "", "end",
                values=(goods["id"], goods["status_label"], goods["title"],
                        goods["price_text"], goods["seller_name"],
                        goods["category_name"]),
                tags=(f"st_{goods['status']}", "price"),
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

    def _reject_selected(self) -> None:
        goods_id = self._selected_audit_id()
        if goods_id is None:
            return
        reason = simpledialog.askstring("驳回", "请输入驳回原因（必填）：") or ""
        if self._run(lambda: self.facade.reject(goods_id, reason), "已驳回"):
            self._refresh_audit()

    def _violate_selected(self) -> None:
        selection = self.audit_tree.selection()
        default = (
            int(self.audit_tree.item(selection[0], "values")[0]) if selection else 0
        )
        goods_id = simpledialog.askinteger(
            "违规下架", "请输入商品编号（已发布/已预约）：",
            initialvalue=default, minvalue=1,
        )
        if goods_id is None:
            return
        reason = simpledialog.askstring("违规下架", "请输入违规原因（必填）：") or ""
        if self._run(lambda: self.facade.violate(goods_id, reason), "已违规下架"):
            self._refresh_audit()

    def _adjust_selected(self) -> None:
        goods_id = self._selected_audit_id()
        if goods_id is None:
            return
        categories = self.facade.list_categories()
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
        actions = theme.card(frame, padding=10)
        ttk.Button(actions, text="刷新", style="Secondary.TButton",
                   command=self._refresh_categories).pack(side="left")
        ttk.Button(actions, text="新增", style="Primary.TButton",
                   command=self._add_category).pack(side="left", padx=6)
        ttk.Button(actions, text="改名", style="Secondary.TButton",
                   command=self._rename_category).pack(side="left")
        ttk.Button(actions, text="停用/启用", style="Secondary.TButton",
                   command=self._toggle_category).pack(side="left", padx=6)
        self.category_tree = self._tree(
            frame,
            ("id", "name", "enabled", "sort"),
            ("编号", "名称", "状态", "排序"),
            (70, 240, 100, 70),
        )
        theme.register_common_tags(self.category_tree)
        self.category_tree.tag_configure("st_enabled", background=theme.OK_BG,
                                         foreground=theme.OK,
                                         font=(theme.FONT, 9, "bold"))
        self.category_tree.tag_configure("st_disabled", background=theme.OFF_BG,
                                         foreground=theme.OFF,
                                         font=(theme.FONT, 9, "bold"))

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
                tags=("st_enabled" if category["enabled"] else "st_disabled",),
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
        controls = theme.card(frame, padding=10)
        ttk.Button(controls, text="刷新", style="Primary.TButton",
                   command=self._refresh_stats).pack(side="left")
        ttk.Label(controls, text="日志类型", style="Card.TLabel").pack(
            side="left", padx=(10, 6))
        self.log_action = ttk.Combobox(
            controls, state="readonly", width=14,
            values=[label for label, _action in _LOG_ACTIONS],
        )
        self.log_action.current(0)
        self.log_action.pack(side="left")
        ttk.Button(controls, text="查询日志", style="Secondary.TButton",
                   command=self._refresh_logs).pack(side="left", padx=8)
        stats_frame = ttk.LabelFrame(frame, text="分类统计（已发布 / 近30天完成）")
        stats_frame.pack(fill="x", padx=8, pady=(4, 6))
        self.stats_tree = self._tree(
            stats_frame,
            ("category", "published", "completed"),
            ("分类", "已发布", "近30天完成"),
            (240, 120, 120),
        )
        log_frame = ttk.LabelFrame(frame, text="操作日志（成功与失败都记录）")
        log_frame.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.log_tree = self._tree(
            log_frame,
            ("time", "operator", "action", "target", "result", "reason"),
            ("时间", "操作者", "操作", "对象", "结果", "失败原因"),
            (150, 70, 100, 120, 60, 200),
        )
        theme.register_common_tags(self.log_tree)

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
        for item in self.log_tree.get_children():
            self.log_tree.delete(item)
        label = self.log_action.get()
        action = next((a for l, a in _LOG_ACTIONS if l == label), None)
        try:
            logs = self.facade.query_logs(action=action)
        except DomainError as exc:
            messagebox.showerror("查询失败", str(exc))
            return
        for log in logs[:200]:
            self.log_tree.insert(
                "", "end",
                values=(log["time"], log["operator_id"], log["action"],
                        f"{log['target_type']}#{log['target_id']}",
                        log["result"], log["fail_reason"]),
                tags=("result_ok" if log["result"] == "成功" else "result_fail",),
            )

    # ------------------------------------------------------------------ 个人中心

    def _build_profile_tab(self, frame: ttk.Frame) -> None:
        panel = theme.card(frame, padding=16)
        self.profile_text = tk.Text(
            panel, height=6, width=66, bg=theme.CARD, fg=theme.INK,
            font=(theme.FONT, 10), relief="flat", highlightthickness=0, bd=0,
        )
        self.profile_text.pack(pady=6)
        actions = tk.Frame(panel, bg=theme.CARD)
        actions.pack()
        ttk.Button(actions, text="修改手机号", style="Primary.TButton",
                   command=self._change_phone).pack(side="left", padx=6)
        ttk.Button(actions, text="注销账号", style="Danger.TButton",
                   command=self._cancel_account).pack(side="left", padx=6)
        self._refresh_profile()

    def _refresh_profile(self) -> None:
        if not hasattr(self, "profile_text"):
            return
        profile = self.facade.my_profile()
        self.profile_text.delete("1.0", "end")
        self.profile_text.insert(
            "1.0",
            f"用户名：{profile['username']}\n"
            f"综合评分：{profile['credit_text']}\n"
            "提示：注销后商品对外不可见；存在未完成预约时不能注销。",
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
        self.window.title(f"商品详情 #{detail['id']} {detail['title']}")
        self.window.geometry("600x500")
        self.window.configure(bg=theme.BG)
        self._build()

    def _build(self) -> None:
        detail = self.detail
        theme.header_bar(self.window, "商品详情")
        panel = theme.card(self.window, padding=14)
        text = (
            f"标题：{detail['title']}\n"
            f"状态：{detail['status_label']}\n"
            f"价格：￥{detail['price_text']}\n"
            f"分类：{detail['category_name']}\n"
            f"卖家：{detail['seller_name']}（综合评分：{detail['seller_credit_text']}）\n"
            f"图片：{len(detail.get('images', []))} 张\n"
            f"描述：{detail['description'] or '（无）'}"
        )
        if detail["reject_reason"]:
            text += f"\n驳回原因：{detail['reject_reason']}"
        if detail["violation_reason"]:
            text += f"\n违规原因：{detail['violation_reason']}"
        info = tk.Text(panel, height=14, width=64, bg=theme.CARD, fg=theme.INK2,
                       font=(theme.FONT, 10), relief="flat", highlightthickness=0)
        info.pack(padx=4, pady=4)
        info.insert("1.0", text)
        info.config(state="disabled")
        info.tag_configure("price", foreground=theme.PRIMARY,
                           font=(theme.FONT, 12, "bold"))
        info.tag_configure("head", foreground=theme.INK,
                           font=(theme.FONT, 11, "bold"))
        info.tag_add("head", "1.0", "1.6")
        info.tag_add("price", "3.0", "3.8")

        buttons = tk.Frame(panel, bg=theme.CARD)
        buttons.pack(pady=(8, 0))
        if detail["status"] in ("published", "reserved") and not detail["is_mine"]:
            ttk.Button(buttons, text="预约 / 加入候补", style="Primary.TButton",
                       command=self._reserve).pack(side="left", padx=6)
        if self.owner.facade.is_admin:
            ttk.Button(buttons, text="违规下架", style="Danger.TButton",
                       command=self._violate).pack(side="left", padx=6)
            ttk.Button(buttons, text="调整分类", style="Secondary.TButton",
                       command=self._adjust).pack(side="left", padx=6)
        ttk.Button(buttons, text="关闭", style="Secondary.TButton",
                   command=self.window.destroy).pack(side="left", padx=6)
        tk.Label(
            self.window, text="REQ-009 / 022 / 024 / 026 · 预约成功前联系方式不可见",
            bg=theme.BG, fg=theme.MUTED, font=(theme.FONT, 9),
        ).pack(side="bottom", anchor="w", padx=12, pady=6)

    def _reserve(self) -> None:
        extra = simpledialog.askstring("预约", "另填联系方式（可选，默认使用注册手机号）：")
        extra = extra or ""
        try:
            result = self.owner.facade.reserve(self.detail["id"], extra)
            messagebox.showinfo("预约结果", result["message"])
            self.window.destroy()
        except DomainError as exc:
            messagebox.showerror("预约失败", str(exc))

    def _violate(self) -> None:
        reason = simpledialog.askstring("违规下架", "违规原因（必填）：") or ""
        if self.owner._run(
            lambda: self.owner.facade.violate(self.detail["id"], reason),
            "已违规下架",
        ):
            self.window.destroy()

    def _adjust(self) -> None:
        categories = self.owner.facade.list_categories()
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
        self.window.geometry("620x540")
        self.window.configure(bg=theme.BG)
        self._build()

    def _build(self) -> None:  # pylint: disable=too-many-locals
        theme.header_bar(self.window, "商品编辑")
        panel = theme.card(self.window, padding=14)
        form = tk.Frame(panel, bg=theme.CARD)
        form.pack(fill="x")
        fields: dict[str, ttk.Entry] = {}
        initial = {
            "title": self.detail.get("title", ""),
            "description": self.detail.get("description", ""),
            "price": self.detail.get("price_text", ""),
        }
        for index, (key, label, width) in enumerate(
            (("title", "标题", 46), ("description", "描述", 46),
             ("price", "价格（元）", 16))
        ):
            ttk.Label(form, text=label, style="Card.TLabel").grid(
                row=index, column=0, sticky="e", pady=3, padx=(0, 8))
            entry = ttk.Entry(form, width=width)
            entry.insert(0, initial[key])
            entry.grid(row=index, column=1, pady=3)
            fields[key] = entry
        ttk.Label(form, text="分类", style="Card.TLabel").grid(
            row=3, column=0, sticky="e", pady=3, padx=(0, 8))
        categories = self.owner.facade.list_categories(enabled_only=True)
        self.category_var = tk.StringVar()
        category_box = ttk.Combobox(form, state="readonly", width=24,
                                    textvariable=self.category_var)
        category_box["values"] = [f"{c['id']} {c['name']}" for c in categories]
        current = self.detail.get("category_id")
        for category in categories:
            if category["id"] == current:
                category_box.set(f"{category['id']} {category['name']}")
                break
        category_box.grid(row=3, column=1, pady=3, sticky="w")
        self.category_box = category_box

        ttk.Label(form, text="图片", style="Card.TLabel").grid(
            row=4, column=0, sticky="ne", pady=3, padx=(0, 8))
        image_frame = tk.Frame(form, bg=theme.CARD)
        image_frame.grid(row=4, column=1, sticky="w", pady=3)
        self.image_list = tk.Listbox(
            image_frame, width=50, height=6, bg=theme.CARD, fg=theme.INK2,
            font=(theme.FONT, 9), relief="solid", bd=1,
            highlightbackground=theme.LINE, highlightcolor=theme.PRIMARY,
            selectbackground=theme.PRIMARY_SOFT, selectforeground=theme.INK,
        )
        self.image_list.pack(side="left")
        for path in self.image_paths:
            self.image_list.insert("end", path)
        image_buttons = tk.Frame(image_frame, bg=theme.CARD)
        image_buttons.pack(side="left", padx=6)
        ttk.Button(image_buttons, text="添加", style="Secondary.TButton",
                   command=self._add_images).pack(pady=3)
        ttk.Button(image_buttons, text="移除", style="Secondary.TButton",
                   command=self._remove_image).pack(pady=3)
        ttk.Label(
            panel, text="规则：jpg/png、≤12 张、单张 ≤5MB；价格 >0 且最多两位小数",
            style="CardCaption.TLabel",
        ).pack(anchor="w", pady=(6, 0))

        buttons = tk.Frame(panel, bg=theme.CARD)
        buttons.pack(pady=(10, 0))
        ttk.Button(buttons, text="保存", style="Primary.TButton",
                   command=lambda: self._save(fields)).pack(side="left", padx=8)
        ttk.Button(buttons, text="取消", style="Secondary.TButton",
                   command=self.window.destroy).pack(side="left", padx=8)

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

    def _save(self, fields) -> None:
        category_text = self.category_var.get()
        if not category_text:
            messagebox.showerror("保存失败", "请选择分类")
            return
        category_id = int(category_text.split()[0])

        def save_draft_action():
            return self.owner.facade.save_draft(
                fields["title"].get(), fields["description"].get(),
                fields["price"].get(), category_id, self.image_paths,
                self.goods_id,
            )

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
            success = "草稿已保存"
        if self.owner._run(action, success):
            self.window.destroy()


def run_gui(app) -> None:
    """启动 tkinter 图形界面。"""
    root = tk.Tk()
    SecondhandApp(root, app)
    root.mainloop()
