# -*- coding: utf-8 -*-
"""命令行交互界面：菜单式操作，所有业务都走 ApplicationFacade。

CLI 与 GUI 共用同一套 facade，因此权限拦截、状态机校验、日志记录与
GUI 完全一致；CLI 主要用于无图形环境下的功能演示与验收。
"""

from __future__ import annotations

import sys
from typing import Callable, Optional

from secondhand.domain.enums import CodePurpose, GoodsStatus, LogAction
from secondhand.domain.errors import DomainError

_GOODS_STATUS_OPTIONS = [
    ("0", None, "全部（已发布）"),
    ("1", GoodsStatus.PUBLISHED, "已发布"),
    ("2", GoodsStatus.RESERVED, "已预约"),
    ("3", GoodsStatus.DRAFT, "草稿"),
    ("4", GoodsStatus.PENDING, "待审核"),
    ("5", GoodsStatus.COMPLETED, "交易完成"),
    ("6", GoodsStatus.OFF_SHELF, "已下架"),
    ("7", GoodsStatus.VIOLATION_OFF, "违规下架"),
]


class ConsoleApp:
    """菜单式命令行界面。"""

    def __init__(self, facade, output=None):
        self.facade = facade
        self.out = output or sys.stdout
        self.last_result = None

    # ------------------------------------------------------------------ 基础工具

    def _print(self, text: str = "") -> None:
        print(text, file=self.out)

    def _input(self, prompt: str) -> str:
        self.out.write(prompt)
        self.out.flush()
        line = sys.stdin.readline()
        if line == "":
            raise EOFError
        return line.strip()

    def _safe(self, action: Callable, *args, **kwargs) -> bool:
        """执行 facade 调用；成功返回 True（结果在 last_result），失败打印并返回 False。"""
        try:
            self.last_result = action(*args, **kwargs)
            return True
        except DomainError as exc:
            self._print(f"× {exc}")
            self.last_result = None
            return False

    def run(self) -> None:
        """主循环。"""
        self._print("=" * 60)
        self._print("校园二手交易系统（实验三）· 命令行模式")
        self._print("默认管理员：admin / admin123456")
        self._print("输入数字选择功能，输入 0 退出")
        self._print("=" * 60)
        while True:
            user = self.facade.current_user
            if user is None:
                if not self._guest_menu():
                    return
            elif user.is_admin:
                if not self._admin_menu():
                    return
            elif not self._user_menu():
                return

    # ------------------------------------------------------------------ 访客菜单

    def _guest_menu(self) -> bool:
        self._print("\n[未登录] 1 登录  2 注册  3 浏览商品  0 退出")
        choice = self._input("请选择：")
        if choice == "1":
            self._login()
        elif choice == "2":
            self._register()
        elif choice == "3":
            self._browse()
        elif choice == "0":
            return False
        return True

    def _login(self) -> None:
        username = self._input("用户名：")
        password = self._input("密码：")
        if self._safe(self.facade.login, username, password):
            user = self.last_result
            self._print(f"√ 欢迎回来，{user.username}（{user.role.label}）")

    def _register(self) -> None:
        username = self._input("用户名：")
        password = self._input("密码：")
        phone = self._input("手机号：")
        if not self._safe(self.facade.send_code, phone, CodePurpose.REGISTER):
            return
        code = self.last_result
        self._print(f"[模拟短信] 验证码已发送（课程环境 Mock 网关）：{code}")
        typed = self._input("请输入验证码：")
        if self._safe(self.facade.register, username, password, phone, typed):
            user = self.last_result
            self._print(f"√ 注册成功，账号：{user.username}")

    # ------------------------------------------------------------------ 普通用户菜单

    def _user_menu(self) -> bool:
        self._print(
            "\n[用户] 1 浏览商品  2 商品详情  3 预约/候补  4 我的预约"
            "  5 我收到的预约  6 我的商品  7 发商品  8 评价  9 个人中心"
            "  10 退出登录  0 退出"
        )
        choice = self._input("请选择：")
        if choice == "1":
            self._browse()
        elif choice == "2":
            self._goods_detail()
        elif choice == "3":
            self._reserve()
        elif choice == "4":
            self._my_reservations()
        elif choice == "5":
            self._received_reservations()
        elif choice == "6":
            self._my_goods()
        elif choice == "7":
            self._create_goods()
        elif choice == "8":
            self._review_flow()
        elif choice == "9":
            self._profile()
        elif choice == "10":
            self.facade.logout()
            self._print("已退出登录")
        elif choice == "0":
            return False
        return True

    # ------------------------------------------------------------------ 管理员菜单

    def _admin_menu(self) -> bool:
        self._print(
            "\n[管理员] 1 浏览商品  2 审核台  3 违规下架  4 分类管理  5 统计"
            "  6 日志查询  7 退出登录  0 退出"
        )
        choice = self._input("请选择：")
        if choice == "1":
            self._browse(admin=True)
        elif choice == "2":
            self._audit()
        elif choice == "3":
            self._violate()
        elif choice == "4":
            self._category_manage()
        elif choice == "5":
            self._stats()
        elif choice == "6":
            self._logs()
        elif choice == "7":
            self.facade.logout()
            self._print("已退出登录")
        elif choice == "0":
            return False
        return True

    # ------------------------------------------------------------------ 浏览/详情

    def _pick_status(self) -> Optional[GoodsStatus]:
        for key, _status, label in _GOODS_STATUS_OPTIONS:
            self._print(f"  {key} {label}")
        choice = self._input("选择（回车=0）：") or "0"
        for key, status, _label in _GOODS_STATUS_OPTIONS:
            if choice == key:
                return status
        return None

    def _browse(self, admin: bool = False) -> None:
        keyword = self._input("关键词（回车=不限）：")
        category_text = self._input("分类ID（回车=不限）：")
        price_min = self._input("最低价（元，回车=不限）：")
        price_max = self._input("最高价（元，回车=不限）：")
        status = None
        if admin or self.facade.current_user is not None:
            status = self._pick_status()
        category_id = int(category_text) if category_text.strip() else None
        if not self._safe(
            self.facade.search, keyword, category_id, price_min, price_max, status
        ):
            return
        items = self.last_result
        if not items:
            self._print("（无结果）")
            return
        self._print(f"共 {len(items)} 件：")
        for goods in items:
            self._print(
                f"  #{goods['id']} [{goods['status_label']}] {goods['title']}"
                f" ￥{goods['price_text']} 分类:{goods['category_name']}"
                f" 卖家:{goods['seller_name']}(评分:{goods['seller_credit_text']})"
            )

    def _goods_detail(self) -> None:
        goods_id = int(self._input("商品编号：") or "0")
        if not self._safe(self.facade.goods_detail, goods_id):
            return
        detail = self.last_result
        self._print(
            f"#{detail['id']} {detail['title']}（{detail['status_label']}）\n"
            f"价格：￥{detail['price_text']}  分类：{detail['category_name']}\n"
            f"卖家：{detail['seller_name']}（评分：{detail['seller_credit_text']}）\n"
            f"描述：{detail['description'] or '（无）'}\n"
            f"图片：{len(detail.get('images', []))} 张"
        )
        if detail["reject_reason"]:
            self._print(f"驳回原因：{detail['reject_reason']}")
        if detail["violation_reason"]:
            self._print(f"违规原因：{detail['violation_reason']}")

    # ------------------------------------------------------------------ 预约流程

    def _reserve(self) -> None:
        goods_id = int(self._input("商品编号：") or "0")
        extra = self._input("另填联系方式（回车=仅用注册手机号）：")
        if self._safe(self.facade.reserve, goods_id, extra):
            self._print(f"√ {self.last_result['message']}")

    def _my_reservations(self) -> None:
        if not self._safe(self.facade.my_reservations):
            return
        items = self.last_result
        if not items:
            self._print("（暂无预约记录）")
            return
        for reservation in items:
            position = (
                f" 顺位:{reservation['position']}"
                if reservation["position"] is not None
                else ""
            )
            contact = " 可看联系方式" if reservation["contact_visible"] else ""
            self._print(
                f"  预约#{reservation['id']} 商品:{reservation['goods_title']}"
                f" [{reservation['status_label']}]{position}{contact}"
            )
        self._print("操作：c 取消  d 确认完成  v 看联系方式  b 返回")
        choice = self._input("请选择：")
        if choice in ("c", "d", "v"):
            reservation_id = int(self._input("预约编号：") or "0")
            if choice == "c":
                self._safe(self.facade.cancel_reservation, reservation_id)
            elif choice == "d":
                self._safe(self.facade.complete_reservation, reservation_id)
            else:
                self._show_contact(reservation_id)

    def _received_reservations(self) -> None:
        if not self._safe(self.facade.received_reservations):
            return
        items = self.last_result
        if not items:
            self._print("（暂无买家预约）")
            return
        for reservation in items:
            contact = " 可看联系方式" if reservation["contact_visible"] else ""
            self._print(
                f"  预约#{reservation['id']} 商品:{reservation['goods_title']}"
                f" 买家:{reservation['buyer_name']}"
                f" [{reservation['status_label']}]{contact}"
            )
        self._print("操作：c 确认  r 拒绝/取消  v 看联系方式  b 返回")
        choice = self._input("请选择：")
        if choice in ("c", "r", "v"):
            reservation_id = int(self._input("预约编号：") or "0")
            if choice == "c":
                extra = self._input("另填联系方式（回车=仅用注册手机号）：")
                self._safe(self.facade.confirm_reservation, reservation_id, extra)
            elif choice == "r":
                self._safe(self.facade.cancel_reservation, reservation_id)
            else:
                self._show_contact(reservation_id)

    def _show_contact(self, reservation_id: int) -> None:
        if self._safe(self.facade.contact_of, reservation_id):
            contact = self.last_result
            extra = (
                f"；其他联系方式：{contact['extra_contact']}"
                if contact["extra_contact"]
                else ""
            )
            self._print(f"对方（{contact['side']}）手机号：{contact['phone']}{extra}")

    # ------------------------------------------------------------------ 商品管理

    def _my_goods(self) -> None:
        if not self._safe(self.facade.my_goods):
            return
        items = self.last_result
        if not items:
            self._print("（暂无商品）")
            return
        for goods in items:
            reason = (
                f" 驳回原因:{goods['reject_reason']}" if goods["reject_reason"] else ""
            )
            self._print(
                f"  #{goods['id']} [{goods['status_label']}] {goods['title']}"
                f" ￥{goods['price_text']}{reason}"
            )
        self._print("操作：e 编辑草稿  s 提交审核  w 撤回  o 下架  b 返回")
        choice = self._input("请选择：")
        if choice in ("e", "s", "w", "o"):
            goods_id = int(self._input("商品编号：") or "0")
            if choice == "e":
                self._edit_goods(goods_id)
            elif choice == "s":
                if self._safe(self.facade.submit_for_review, goods_id):
                    self._print("√ 已提交审核")
            elif choice == "w":
                if self._safe(self.facade.withdraw, goods_id):
                    self._print("√ 已撤回为草稿")
            elif choice == "o":
                if self._safe(self.facade.off_shelf, goods_id):
                    self._print("√ 已下架")

    def _create_goods(self) -> None:
        title = self._input("标题：")
        description = self._input("描述：")
        price = self._input("价格（元）：")
        categories = self.facade.list_categories(enabled_only=True)
        for category in categories:
            self._print(f"  {category['id']} {category['name']}")
        category_id = int(self._input("分类ID：") or "0")
        images = self._input("图片路径，多个用逗号分隔（回车=无图）：")
        paths = [part.strip() for part in images.split(",") if part.strip()]
        if self._safe(
            self.facade.save_draft, title, description, price, category_id, paths
        ):
            goods = self.last_result
            self._print(f"√ 草稿已保存，商品编号 #{goods['id']}")

    def _edit_goods(self, goods_id: int) -> None:
        if not self._safe(self.facade.goods_detail, goods_id):
            return
        detail = self.last_result
        title = self._input(f"标题（回车保留：{detail['title']}）：") or detail["title"]
        description = (
            self._input(f"描述（回车保留：{detail['description']}）：")
            or detail["description"]
        )
        price = (
            self._input(f"价格（回车保留：{detail['price_text']}）：")
            or detail["price_text"]
        )
        category_id = int(
            self._input(f"分类ID（回车保留：{detail['category_id']}）：")
            or detail["category_id"]
        )
        current_images = [image["url"] for image in detail.get("images", [])]
        images = self._input(
            f"图片路径，逗号分隔（回车保留现有 {len(current_images)} 张）："
        )
        paths = (
            [part.strip() for part in images.split(",") if part.strip()]
            if images.strip()
            else current_images
        )
        if detail["status"] == "draft":
            if self._safe(
                self.facade.save_draft,
                title, description, price, category_id, paths, goods_id,
            ):
                self._print("√ 草稿已更新")
        elif detail["status"] == "published":
            if self._safe(
                self.facade.modify_published,
                goods_id, title, description, price, category_id, paths,
            ):
                self._print("√ 已修改，商品回到待审核，将重新审核")
        else:
            self._print(f"× 当前状态「{detail['status_label']}」不能编辑")

    # ------------------------------------------------------------------ 评价

    def _review_flow(self) -> None:
        if not self._safe(self.facade.my_reservations):
            return
        buyer_side = self.last_result
        if not self._safe(self.facade.received_reservations):
            return
        seller_side = self.last_result
        seen: set[int] = set()
        completed = []
        for reservation in buyer_side + seller_side:
            if reservation["id"] in seen:
                continue
            seen.add(reservation["id"])
            if reservation["status"] == "completed" and not self.facade.has_reviewed(
                reservation["id"]
            ):
                completed.append(reservation)
        if not completed:
            self._print("（没有待评价的已完成交易）")
            return
        for reservation in completed:
            self._print(f"  交易#{reservation['id']} 商品:{reservation['goods_title']}")
        reservation_id = int(self._input("交易编号：") or "0")
        score = int(self._input("评分（1-5）：") or "0")
        comment = self._input("评价内容（回车=无）：")
        if self._safe(self.facade.review, reservation_id, score, comment):
            self._print("√ 评价成功")

    # ------------------------------------------------------------------ 个人中心

    def _profile(self) -> None:
        if not self._safe(self.facade.my_profile):
            return
        profile = self.last_result
        user = self.facade.current_user
        role_label = user.role.label if user else ""
        self._print(
            f"用户名：{profile['username']}  角色：{role_label}\n"
            f"综合评分：{profile['credit_text']}"
        )
        self._print("操作：1 修改手机号  2 注销账号  b 返回")
        choice = self._input("请选择：")
        if choice == "1":
            self._change_phone(user)
        elif choice == "2":
            confirm = self._input("确认注销账号？（输入 yes 确认）：")
            if confirm.lower() == "yes" and self._safe(self.facade.cancel_account):
                self._print("√ 账号已注销")

    def _change_phone(self, user) -> None:
        new_phone = self._input("新手机号：")
        if not self._safe(
            self.facade.send_code, user.phone or "", CodePurpose.CHANGE_PHONE_OLD
        ):
            return
        old_code = self.last_result
        if not self._safe(
            self.facade.send_code, new_phone, CodePurpose.CHANGE_PHONE_NEW
        ):
            return
        new_code = self.last_result
        self._print(f"[模拟短信] 旧号验证码：{old_code}；新号验证码：{new_code}")
        typed_old = self._input("旧号验证码：")
        typed_new = self._input("新号验证码：")
        if self._safe(self.facade.change_phone, new_phone, typed_old, typed_new):
            self._print("√ 手机号已修改")

    # ------------------------------------------------------------------ 管理员功能

    def _audit(self) -> None:
        if not self._safe(
            self.facade.search, "", None, "", "", GoodsStatus.PENDING
        ):
            return
        items = self.last_result
        if not items:
            self._print("（没有待审核商品）")
            return
        for goods in items:
            self._print(
                f"  #{goods['id']} {goods['title']} ￥{goods['price_text']}"
                f" 卖家:{goods['seller_name']}"
            )
        self._print("操作：a 通过  r 驳回  b 返回")
        choice = self._input("请选择：")
        if choice in ("a", "r"):
            goods_id = int(self._input("商品编号：") or "0")
            if choice == "a":
                if self._safe(self.facade.approve, goods_id):
                    self._print("√ 已通过")
            else:
                reason = self._input("驳回原因：")
                if self._safe(self.facade.reject, goods_id, reason):
                    self._print("√ 已驳回")

    def _violate(self) -> None:
        goods_id = int(self._input("商品编号：") or "0")
        reason = self._input("违规原因：")
        if self._safe(self.facade.violate, goods_id, reason):
            self._print("√ 已违规下架")

    def _category_manage(self) -> None:
        categories = self.facade.list_categories()
        for category in categories:
            state = "启用" if category["enabled"] else "停用"
            self._print(f"  {category['id']} {category['name']}（{state}）")
        self._print("操作：a 新增  r 改名  t 停用/启用  b 返回")
        choice = self._input("请选择：")
        if choice == "a":
            name = self._input("分类名：")
            if self._safe(self.facade.add_category, name):
                self._print("√ 已新增")
        elif choice in ("r", "t"):
            category_id = int(self._input("分类ID：") or "0")
            if choice == "r":
                name = self._input("新名称：")
                if self._safe(self.facade.rename_category, category_id, name):
                    self._print("√ 已改名")
            else:
                enabled = self._input("启用？(y/n)：").lower() == "y"
                if self._safe(
                    self.facade.set_category_enabled, category_id, enabled
                ):
                    self._print("√ 已更新")

    def _stats(self) -> None:
        if not self._safe(self.facade.stats):
            return
        for row in self.last_result:
            state = "启用" if row["enabled"] else "停用"
            self._print(
                f"  {row['category']}（{state}）：已发布 {row['published']} 件，"
                f"近 30 天完成 {row['completed_30d']} 件"
            )

    def _logs(self) -> None:
        action_text = self._input("操作类型（回车=全部，如 reserve/approve）：")
        action = None
        if action_text.strip():
            try:
                action = LogAction(action_text.strip())
            except ValueError:
                self._print("× 未知操作类型")
                return
        if not self._safe(self.facade.query_logs, action, None, None, None):
            return
        logs = self.last_result
        if not logs:
            self._print("（无日志）")
            return
        for log in logs[:30]:
            reason = f"（{log['fail_reason']}）" if log["fail_reason"] else ""
            self._print(
                f"  {log['time']} 操作者#{log['operator_id']} {log['action']}"
                f" 对象:{log['target_type']}#{log['target_id']} {log['result']}{reason}"
            )


def run_console(app) -> None:
    """启动命令行界面。"""
    console = ConsoleApp(app.facade)
    try:
        console.run()
    except EOFError:
        print()
