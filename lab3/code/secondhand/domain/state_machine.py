# -*- coding: utf-8 -*-
"""状态机：把实验一的状态转换表固化为转移表，可脱离数据库单元测试。

- 商品状态机：REQ-005 列出的 7 状态与允许转换，未列出的转换一律拒绝；
- 预约状态机：REQ-009～013、REQ-021、REQ-030 的转换，含候补递补与作废。

状态机只回答“能不能转、转到哪”，不读写数据库（实验二包图约定），
非法转换抛 :class:`IllegalTransitionError` 且不产生副作用。
"""

from __future__ import annotations

from typing import Final, Optional

from secondhand.domain.enums import (
    GoodsAction,
    GoodsStatus,
    ReservationAction,
    ReservationStatus,
)
from secondhand.domain.errors import IllegalTransitionError

_GOODS_TRANSITIONS: Final[dict[GoodsStatus, dict[GoodsAction, GoodsStatus]]] = {
    GoodsStatus.DRAFT: {
        GoodsAction.SUBMIT: GoodsStatus.PENDING,
    },
    GoodsStatus.PENDING: {
        GoodsAction.APPROVE: GoodsStatus.PUBLISHED,
        GoodsAction.REJECT: GoodsStatus.DRAFT,
        GoodsAction.WITHDRAW: GoodsStatus.DRAFT,
    },
    GoodsStatus.PUBLISHED: {
        GoodsAction.RESERVE: GoodsStatus.RESERVED,
        GoodsAction.OFF_SHELF: GoodsStatus.OFF_SHELF,
        GoodsAction.VIOLATE: GoodsStatus.VIOLATION_OFF,
        GoodsAction.MODIFY: GoodsStatus.PENDING,
    },
    GoodsStatus.RESERVED: {
        GoodsAction.RELEASE: GoodsStatus.PUBLISHED,
        GoodsAction.COMPLETE: GoodsStatus.COMPLETED,
        GoodsAction.VIOLATE: GoodsStatus.VIOLATION_OFF,
    },
}

_RESERVATION_TRANSITIONS: Final[
    dict[ReservationStatus, dict[ReservationAction, ReservationStatus]]
] = {
    ReservationStatus.WAITING_CONFIRM: {
        ReservationAction.CONFIRM: ReservationStatus.CONFIRMED,
        ReservationAction.REFUSE: ReservationStatus.REFUSED,
        ReservationAction.CANCEL: ReservationStatus.CANCELLED,
        ReservationAction.VOID: ReservationStatus.VOID,
    },
    ReservationStatus.CONFIRMED: {
        ReservationAction.COMPLETE: ReservationStatus.COMPLETED,
        ReservationAction.CANCEL: ReservationStatus.CANCELLED,
        ReservationAction.VOID: ReservationStatus.VOID,
    },
    ReservationStatus.WAITLIST: {
        ReservationAction.PROMOTE: ReservationStatus.WAITING_CONFIRM,
        ReservationAction.VOID: ReservationStatus.VOID,
    },
}


class GoodsStateMachine:
    """商品状态机（图 2.4a）。"""

    @staticmethod
    def can_transit(current: GoodsStatus, action: GoodsAction) -> bool:
        """判断动作是否合法，不改变任何状态。"""
        return action in _GOODS_TRANSITIONS.get(current, {})

    @staticmethod
    def next(current: GoodsStatus, action: GoodsAction) -> GoodsStatus:
        """返回合法转换的下一状态，非法转换抛异常。"""
        target: Optional[GoodsStatus] = _GOODS_TRANSITIONS.get(current, {}).get(action)
        if target is None:
            raise IllegalTransitionError(
                f"商品状态「{current.label}」不允许执行「{action.value}」"
            )
        return target


class ReservationStateMachine:
    """预约状态机（图 2.4b）。"""

    @staticmethod
    def can_transit(current: ReservationStatus, action: ReservationAction) -> bool:
        """判断动作是否合法，不改变任何状态。"""
        return action in _RESERVATION_TRANSITIONS.get(current, {})

    @staticmethod
    def next(current: ReservationStatus, action: ReservationAction) -> ReservationStatus:
        """返回合法转换的下一状态，非法转换抛异常。"""
        target: Optional[ReservationStatus] = _RESERVATION_TRANSITIONS.get(current, {}).get(
            action
        )
        if target is None:
            raise IllegalTransitionError(
                f"预约状态「{current.label}」不允许执行「{action.value}」"
            )
        return target

    @staticmethod
    def is_active(status: ReservationStatus) -> bool:
        """有效预约 = 待卖家确认 ∪ 已确认（REQ-012）。"""
        return status in ReservationStatus.active_states()
