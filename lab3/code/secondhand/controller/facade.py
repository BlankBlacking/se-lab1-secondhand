# -*- coding: utf-8 -*-
"""应用门面：GUI 与 CLI 共用的统一入口（对应实验二包图的 controller 层）。

职责只有两件：①会话与角色拦截（REQ-002）；②把领域对象映射成界面视图
字典。业务规则全部在 service 层，本层不写业务判断。普通用户不能执行
管理员操作、不能查询全站日志等权限约束都集中在这里检查。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from secondhand.domain.entities import Goods, Reservation, User
from secondhand.domain.enums import CodePurpose, GoodsStatus, LogAction, ReservationStatus
from secondhand.domain.errors import PermissionDeniedError, ValidationError
from secondhand.repository.timeutil import format_price, parse_price_cents

if TYPE_CHECKING:
    from secondhand.service.context import AppContext


class ApplicationFacade:
    """统一的接口门面：会话 + 角色拦截 + 视图映射。"""

    def __init__(self, app: AppContext):
        self._app = app
        self._user: Optional[User] = None

    # ------------------------------------------------------------------ 会话

    @property
    def current_user(self) -> Optional[User]:
        """当前登录用户；未登录返回 None。"""
        return self._user

    @property
    def is_admin(self) -> bool:
        """当前用户是否为管理员。"""
        return self._user is not None and self._user.is_admin

    def login(self, username: str, password: str) -> User:
        """登录并写入会话。"""
        user = self._app.auth_service.login(username, password)
        self._user = user
        return user

    def logout(self) -> None:
        """退出登录。"""
        self._user = None

    def register(self, username: str, password: str, phone: str, code: str) -> User:
        """注册并自动登录（REQ-001、REQ-031）。"""
        user = self._app.auth_service.register(username, password, phone, code)
        self._user = user
        return user

    def send_code(self, phone: str, purpose: CodePurpose = CodePurpose.REGISTER) -> str:
        """发送验证码，返回验证码内容（Mock 网关下供界面展示）。"""
        return self._app.auth_service.send_code(phone, purpose)

    def change_phone(self, new_phone: str, old_code: str, new_code: str) -> None:
        """修改注册手机号：旧号、新号双重验证（REQ-032）。"""
        self._require_login()
        self._app.auth_service.change_phone(
            self._user.id, new_phone, old_code, new_code
        )
        self._user = self._app.user_repo.get(self._user.id)

    def cancel_account(self) -> None:
        """注销账号（REQ-033）。"""
        self._require_login()
        self._app.auth_service.cancel_account(self._user.id)
        self._user = None

    def my_profile(self) -> dict:
        """当前用户资料。"""
        self._require_login()
        return self.user_card(self._user.id)

    def user_card(self, user_id: int) -> dict:
        """公开的用户名片：注销账号对外显示“已注销”（REQ-033）。"""
        user = self._app.auth_service.get_user(user_id)
        if user is None or user.is_cancelled:
            return {"id": user_id, "username": "已注销", "status_label": "已注销",
                    "credit_text": "无", "exists": False}
        return {
            "id": user.id,
            "username": user.username,
            "status_label": user.status.label,
            "credit_text": self._app.review_service.credit_text(user.id),
            "exists": True,
        }

    # ------------------------------------------------------------------ 分类

    def list_categories(self, enabled_only: bool = False) -> list[dict]:
        """分类列表（含访客查询）。"""
        return [
            {
                "id": category.id,
                "name": category.name,
                "enabled": category.enabled,
                "sort_no": category.sort_no,
            }
            for category in self._app.category_service.list(enabled_only=enabled_only)
        ]

    def add_category(self, name: str) -> None:
        """新增分类（管理员，REQ-028）。"""
        self._require_admin()
        self._app.category_service.add(name)

    def rename_category(self, category_id: int, name: str) -> None:
        """改名（管理员，REQ-028）。"""
        self._require_admin()
        self._app.category_service.rename(category_id, name)

    def set_category_enabled(self, category_id: int, enabled: bool) -> None:
        """启停用（管理员，REQ-028）。"""
        self._require_admin()
        self._app.category_service.set_enabled(category_id, enabled)

    # ------------------------------------------------------------------ 查询

    def search(
        self,
        keyword: str = "",
        category_id: Optional[int] = None,
        price_min: str = "",
        price_max: str = "",
        status: Optional[GoodsStatus] = None,
    ) -> list[dict]:
        """组合查询（REQ-008）：按角色裁剪可见范围。"""
        try:
            min_cents = parse_price_cents(price_min) or None
        except ValueError as exc:
            raise ValidationError(f"价格下限：{exc}") from None
        try:
            max_cents = parse_price_cents(price_max) or None
        except ValueError as exc:
            raise ValidationError(f"价格上限：{exc}") from None
        from secondhand.domain.entities import GoodsQuery

        goods_list = self._app.search_service.query(
            self._user,
            GoodsQuery(
                keyword=keyword.strip() or None,
                category_id=category_id,
                price_min_cents=min_cents,
                price_max_cents=max_cents,
                status=status,
            ),
        )
        return [self._goods_card(goods) for goods in goods_list]

    def goods_detail(self, goods_id: int) -> dict:
        """商品详情：访客只可见已发布商品（REQ-002）。"""
        goods = self._app.search_service.detail(self._user, goods_id)
        return self._goods_card(goods, with_images=True)

    # ------------------------------------------------------------------ 商品（卖家）

    def save_draft(
        self,
        title: str,
        description: str,
        price: str,
        category_id: int,
        image_paths: Optional[list[str]] = None,
        goods_id: Optional[int] = None,
    ) -> dict:
        """新建/编辑草稿（REQ-003）。"""
        self._require_login()
        price_cents = self._parse_price(price)
        goods = self._app.goods_service.save_draft(
            self._user.id, goods_id, title, description, price_cents,
            category_id, image_paths or [],
        )
        return self._goods_card(goods, with_images=True)

    def submit_for_review(self, goods_id: int) -> None:
        """提交审核（REQ-004）。"""
        self._require_login()
        self._app.goods_service.submit(self._user.id, goods_id)

    def withdraw(self, goods_id: int) -> None:
        """撤回待审核商品（REQ-004）。"""
        self._require_login()
        self._app.goods_service.withdraw(self._user.id, goods_id)

    def modify_published(
        self,
        goods_id: int,
        title: str,
        description: str,
        price: str,
        category_id: int,
        image_paths: Optional[list[str]] = None,
    ) -> dict:
        """修改已发布商品 → 重新审核（REQ-022）。"""
        self._require_login()
        price_cents = self._parse_price(price)
        goods = self._app.goods_service.modify(
            self._user.id, goods_id, title, description, price_cents,
            category_id, image_paths or [],
        )
        return self._goods_card(goods, with_images=True)

    def off_shelf(self, goods_id: int) -> None:
        """卖家下架（REQ-006）。"""
        self._require_login()
        self._app.goods_service.off_shelf(self._user.id, goods_id)

    def my_goods(self) -> list[dict]:
        """卖家名下全部商品（REQ-008）。"""
        self._require_login()
        return [
            self._goods_card(goods)
            for goods in self._app.goods_service.list_by_seller(self._user.id)
        ]

    # ------------------------------------------------------------------ 审核与管理（管理员）

    def approve(self, goods_id: int) -> None:
        """审核通过（REQ-004）。"""
        self._require_admin()
        self._app.goods_service.approve(self._user.id, goods_id)

    def reject(self, goods_id: int, reason: str) -> None:
        """驳回（REQ-004）。"""
        self._require_admin()
        self._app.goods_service.reject(self._user.id, goods_id, reason)

    def violate(self, goods_id: int, reason: str) -> None:
        """违规下架（REQ-007）。"""
        self._require_admin()
        self._app.goods_service.violate(self._user.id, goods_id, reason)

    def adjust_category(self, goods_id: int, category_id: int) -> None:
        """管理员调整分类 → 回到待审核（REQ-029）。"""
        self._require_admin()
        self._app.goods_service.adjust_category(self._user.id, goods_id, category_id)

    def stats(self) -> list[dict]:
        """分类统计：已发布数与近 30 天完成数（REQ-016）。"""
        self._require_admin()
        return self._app.search_service.category_stats()

    def query_logs(
        self,
        action: Optional[LogAction] = None,
        operator_id: Optional[int] = None,
        start: Optional[str] = None,
        end: Optional[str] = None,
    ) -> list[dict]:
        """查询全站操作日志（管理员，REQ-017）。"""
        self._require_admin()
        from datetime import datetime

        from secondhand.domain.entities import LogQuery

        def _parse(text: Optional[str]) -> Optional[datetime]:
            if not text:
                return None
            try:
                return datetime.fromisoformat(text)
            except ValueError:
                raise ValidationError(f"时间格式不合法：{text}") from None

        logs = self._app.log_service.query(
            LogQuery(
                operator_id=operator_id,
                action=action,
                start=_parse(start),
                end=_parse(end),
            )
        )
        return [
            {
                "id": log.id,
                "time": log.created_at.isoformat(timespec="seconds") if log.created_at else "",
                "operator_id": log.operator_id,
                "action": log.action.label,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "result": "成功" if log.result else "失败",
                "fail_reason": log.fail_reason or "",
            }
            for log in logs
        ]

    # ------------------------------------------------------------------ 预约

    def reserve(
        self, goods_id: int, extra_contact: str = "", *,
        request_id: str = "", expected_status: GoodsStatus | None = None,
    ) -> dict:
        """发起预约；已有有效预约时加入候补（REQ-009、REQ-030）。"""
        self._require_login()
        return self._app.reservation_service.reserve(
            self._user.id, goods_id, extra_contact, request_id,
            expected_status=expected_status,
        )

    def cancel_reservation(self, reservation_id: int) -> None:
        """取消/拒绝预约（REQ-010、REQ-021、REQ-035）。"""
        self._require_login()
        self._app.reservation_service.cancel(self._user.id, reservation_id)

    def refuse_reservation(self, reservation_id: int) -> None:
        """卖家拒绝预约（REQ-010）。"""
        self._require_login()
        self._app.reservation_service.refuse(self._user.id, reservation_id)

    def confirm_reservation(self, reservation_id: int, seller_extra_contact: str = "") -> None:
        """卖家确认预约（REQ-011、REQ-024）。"""
        self._require_login()
        self._app.reservation_service.confirm(
            self._user.id, reservation_id, seller_extra_contact
        )

    def complete_reservation(self, reservation_id: int) -> None:
        """买家确认交易完成（REQ-011）。"""
        self._require_login()
        self._app.reservation_service.complete(self._user.id, reservation_id)

    def my_reservations(self) -> list[dict]:
        """我的预约（买家视角，含候补顺位，REQ-030）。"""
        self._require_login()
        return [
            self._reservation_card(reservation)
            for reservation in self._app.reservation_service.list_by_buyer(self._user.id)
        ]

    def received_reservations(self) -> list[dict]:
        """我收到的预约（卖家视角，含历史，REQ-011）。"""
        self._require_login()
        return [
            self._reservation_card(reservation)
            for reservation in self._app.reservation_service.list_by_seller(self._user.id)
        ]

    def contact_of(self, reservation_id: int) -> dict:
        """查看有效预约对方的联系方式（REQ-024）。"""
        self._require_login()
        return self._app.contact_service.get_contact(self._user.id, reservation_id)

    # ------------------------------------------------------------------ 评价

    def review(self, reservation_id: int, score: int, comment: str = "") -> None:
        """对已完成交易中的对方评价（REQ-025）。"""
        self._require_login()
        self._app.review_service.review(
            self._user.id, reservation_id, score, comment
        )

    def has_reviewed(self, reservation_id: int) -> bool:
        """当前用户是否已对该交易评价过（REQ-025）。"""
        self._require_login()
        return self._app.review_repo.exists(reservation_id, self._user.id)

    def credit_text(self, user_id: int) -> str:
        """综合评分展示文本（REQ-026）。"""
        return self._app.review_service.credit_text(user_id)

    # ------------------------------------------------------------------ 内部工具

    def _require_login(self) -> None:
        if self._user is None:
            raise PermissionDeniedError("请先登录")

    def _require_admin(self) -> None:
        self._require_login()
        if not self._user.is_admin:
            raise PermissionDeniedError("该操作仅管理员可用")

    @staticmethod
    def _parse_price(price: str) -> int:
        try:
            return parse_price_cents(price)
        except ValueError as exc:
            raise ValidationError(str(exc)) from None

    def _goods_card(self, goods: Goods, with_images: bool = False) -> dict:
        category = self._app.category_service.get(goods.category_id)
        seller = self._app.user_repo.get(goods.seller_id)
        seller_card = self.user_card(goods.seller_id)
        card = {
            "id": goods.id,
            "title": goods.title,
            "description": goods.description,
            "price_cents": goods.price_cents,
            "price_text": format_price(goods.price_cents),
            "status": goods.status.value,
            "status_label": goods.status.label,
            "category_id": goods.category_id,
            "category_name": category.name if category else "未知分类",
            "seller_id": goods.seller_id,
            "seller_name": seller_card["username"],
            "seller_credit_text": seller_card["credit_text"],
            "reject_reason": goods.reject_reason or "",
            "violation_reason": goods.violation_reason or "",
            "is_mine": seller is not None and self._user is not None
            and seller.id == self._user.id,
        }
        if with_images:
            card["images"] = [
                {"url": image.url, "size_bytes": image.size_bytes}
                for image in self._app.image_repo.list_by_goods(goods.id)
            ]
        return card

    def _reservation_card(self, reservation: Reservation) -> dict:
        goods = self._app.goods_service.get_goods(reservation.goods_id)
        buyer = self._app.auth_service.get_user(reservation.buyer_id)
        seller_id = goods.seller_id if goods else reservation.buyer_id
        seller = self._app.auth_service.get_user(seller_id)
        contact_visible = bool(
            self._user
            and self._app.contact_service.can_view(self._user.id, reservation.id)
        )
        return {
            "id": reservation.id,
            "goods_id": reservation.goods_id,
            "goods_title": goods.title if goods else "商品已删除",
            "goods_status_label": goods.status.label if goods else "",
            "buyer_id": reservation.buyer_id,
            "buyer_name": buyer.username if buyer else "已注销",
            "seller_id": seller_id,
            "seller_name": seller.username if seller else "已注销",
            "status": reservation.status.value,
            "status_label": reservation.status.label,
            "position": reservation.position,
            "extra_contact": (reservation.extra_contact or "")
            if contact_visible or (self._user and self._user.id == reservation.buyer_id)
            else "",
            "contact_visible": contact_visible,
            "has_reviewed": reservation.status is ReservationStatus.COMPLETED
            and self.has_reviewed(reservation.id),
            "is_buyer_side": self._user is not None and self._user.id == reservation.buyer_id,
            "is_seller_side": self._user is not None and self._user.id == seller_id,
            "i_am_buyer": self._user is not None and self._user.id == reservation.buyer_id,
            "i_am_seller": self._user is not None and self._user.id == seller_id,
        }
