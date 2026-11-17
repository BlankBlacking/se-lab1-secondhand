# -*- coding: utf-8 -*-
"""联系方式可见性服务（REQ-024）。

可见性是**实时判定**的：不落任何冗余标记，只看“当前是否存在有效预约且
查询者是买卖双方之一”。预约一旦取消/拒绝/作废/完成，联系方式立即对
双方不可见；候补者递补成为有效预约之前双方互相不可见。
"""

from __future__ import annotations

from typing import Optional

from secondhand.domain.enums import ReservationStatus
from secondhand.domain.errors import IllegalTransitionError, NotFoundError, PermissionDeniedError
from secondhand.repository.goods_repo import GoodsRepository
from secondhand.repository.reservation_repo import ReservationRepository
from secondhand.repository.user_repo import UserRepository


class ContactService:
    """联系方式模块的业务规则。"""

    def __init__(
        self,
        reservation_repo: ReservationRepository,
        goods_repo: GoodsRepository,
        user_repo: UserRepository,
    ):
        self._reservations = reservation_repo
        self._goods = goods_repo
        self._users = user_repo

    def can_view(self, user_id: int, reservation_id: int) -> bool:
        """当前用户是否可以查看该预约对方的联系方式。"""
        reservation = self._reservations.get(reservation_id)
        if reservation is None or reservation.status not in ReservationStatus.active_states():
            return False
        goods = self._goods.get(reservation.goods_id)
        if goods is None:
            return False
        return user_id in (reservation.buyer_id, goods.seller_id)

    def get_contact(self, user_id: int, reservation_id: int) -> dict:
        """返回对方联系方式；不可见时抛异常（REQ-024）。"""
        reservation = self._reservations.get(reservation_id)
        if reservation is None:
            raise NotFoundError("预约不存在")
        if reservation.status not in ReservationStatus.active_states():
            raise IllegalTransitionError("该预约已失效，联系方式不可见")
        goods = self._goods.get(reservation.goods_id)
        if goods is None:
            raise NotFoundError("商品不存在")
        if user_id == reservation.buyer_id:
            seller = self._users.get(goods.seller_id)
            if seller is None or seller.phone is None:
                raise NotFoundError("对方账号信息不存在")
            return {
                "side": "卖家",
                "phone": seller.phone,
                "extra_contact": reservation.seller_extra_contact or "",
            }
        if user_id == goods.seller_id:
            buyer = self._users.get(reservation.buyer_id)
            if buyer is None or buyer.phone is None:
                raise NotFoundError("对方账号信息不存在")
            return {
                "side": "买家",
                "phone": buyer.phone,
                "extra_contact": reservation.extra_contact or "",
            }
        raise PermissionDeniedError("未参与该预约，不能查看联系方式")

    @staticmethod
    def format(contact: Optional[dict]) -> str:
        """把联系方式 dict 格式化为展示文本。"""
        if contact is None:
            return "不可见"
        text = f"{contact['side']}手机号：{contact['phone']}"
        if contact.get("extra_contact"):
            text += f"；其他联系方式：{contact['extra_contact']}"
        return text
