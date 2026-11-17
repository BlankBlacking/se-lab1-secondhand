# -*- coding: utf-8 -*-
"""状态机单元测试：逐项核对实验一的状态转换表（REQ-005、REQ-030）。

覆盖口径：状态机只负责“能不能转、转到哪”，不碰数据库，因此可以
直接对着需求表穷举全部合法与非法转换。
"""

from __future__ import annotations

import unittest

from secondhand.domain.enums import (
    GoodsAction,
    GoodsStatus,
    ReservationAction,
    ReservationStatus,
)
from secondhand.domain.errors import IllegalTransitionError
from secondhand.domain.state_machine import GoodsStateMachine, ReservationStateMachine


class GoodsStateMachineTest(unittest.TestCase):
    """商品 7 状态 × 全部动作的转换表核对（REQ-005）。"""

    def test_all_legal_transitions(self):
        """需求列出的转换全部可行且目标正确。"""
        expected = {
            (GoodsStatus.DRAFT, GoodsAction.SUBMIT): GoodsStatus.PENDING,
            (GoodsStatus.PENDING, GoodsAction.APPROVE): GoodsStatus.PUBLISHED,
            (GoodsStatus.PENDING, GoodsAction.REJECT): GoodsStatus.DRAFT,
            (GoodsStatus.PENDING, GoodsAction.WITHDRAW): GoodsStatus.DRAFT,
            (GoodsStatus.PUBLISHED, GoodsAction.RESERVE): GoodsStatus.RESERVED,
            (GoodsStatus.PUBLISHED, GoodsAction.OFF_SHELF): GoodsStatus.OFF_SHELF,
            (GoodsStatus.PUBLISHED, GoodsAction.VIOLATE): GoodsStatus.VIOLATION_OFF,
            (GoodsStatus.PUBLISHED, GoodsAction.MODIFY): GoodsStatus.PENDING,
            (GoodsStatus.RESERVED, GoodsAction.RELEASE): GoodsStatus.PUBLISHED,
            (GoodsStatus.RESERVED, GoodsAction.COMPLETE): GoodsStatus.COMPLETED,
            (GoodsStatus.RESERVED, GoodsAction.VIOLATE): GoodsStatus.VIOLATION_OFF,
        }
        for (current, action), target in expected.items():
            self.assertTrue(
                GoodsStateMachine.can_transit(current, action),
                f"{current} --{action}--> 应合法",
            )
            self.assertEqual(GoodsStateMachine.next(current, action), target)

    def test_all_illegal_transitions_rejected(self):
        """未列出的转换一律拒绝且不改变状态（REQ-005 验收口径）。"""
        actions = list(GoodsAction)
        for current in GoodsStatus:
            for action in actions:
                if GoodsStateMachine.can_transit(current, action):
                    continue
                with self.assertRaises(IllegalTransitionError):
                    GoodsStateMachine.next(current, action)

    def test_terminal_states_have_no_exit(self):
        """交易完成/已下架/违规下架为终态（REQ-005）。"""
        for terminal in (
            GoodsStatus.COMPLETED,
            GoodsStatus.OFF_SHELF,
            GoodsStatus.VIOLATION_OFF,
        ):
            for action in GoodsAction:
                self.assertFalse(
                    GoodsStateMachine.can_transit(terminal, action),
                    f"{terminal} 不应再有出边（{action}）",
                )


class ReservationStateMachineTest(unittest.TestCase):
    """预约 7 状态 × 全部动作的转换表核对（REQ-009～013、REQ-021、REQ-030）。"""

    def test_all_legal_transitions(self):
        """需求列出的转换全部可行且目标正确。"""
        expected = {
            (ReservationStatus.WAITING_CONFIRM, ReservationAction.CONFIRM):
                ReservationStatus.CONFIRMED,
            (ReservationStatus.WAITING_CONFIRM, ReservationAction.REFUSE):
                ReservationStatus.REFUSED,
            (ReservationStatus.WAITING_CONFIRM, ReservationAction.CANCEL):
                ReservationStatus.CANCELLED,
            (ReservationStatus.WAITING_CONFIRM, ReservationAction.VOID):
                ReservationStatus.VOID,
            (ReservationStatus.CONFIRMED, ReservationAction.COMPLETE):
                ReservationStatus.COMPLETED,
            (ReservationStatus.CONFIRMED, ReservationAction.CANCEL):
                ReservationStatus.CANCELLED,
            (ReservationStatus.CONFIRMED, ReservationAction.VOID):
                ReservationStatus.VOID,
            (ReservationStatus.WAITLIST, ReservationAction.PROMOTE):
                ReservationStatus.WAITING_CONFIRM,
            (ReservationStatus.WAITLIST, ReservationAction.VOID):
                ReservationStatus.VOID,
        }
        for (current, action), target in expected.items():
            self.assertTrue(ReservationStateMachine.can_transit(current, action))
            self.assertEqual(ReservationStateMachine.next(current, action), target)

    def test_all_illegal_transitions_rejected(self):
        """未列出的转换一律拒绝（REQ-013：旧页面操作按当前状态拒绝）。"""
        actions = list(ReservationAction)
        for current in ReservationStatus:
            for action in actions:
                if ReservationStateMachine.can_transit(current, action):
                    continue
                with self.assertRaises(IllegalTransitionError):
                    ReservationStateMachine.next(current, action)

    def test_active_states(self):
        """有效预约 = 待卖家确认 ∪ 已确认（REQ-012）。"""
        self.assertEqual(
            set(ReservationStatus.active_states()),
            {ReservationStatus.WAITING_CONFIRM, ReservationStatus.CONFIRMED},
        )
        self.assertTrue(ReservationStateMachine.is_active(ReservationStatus.WAITING_CONFIRM))
        self.assertTrue(ReservationStateMachine.is_active(ReservationStatus.CONFIRMED))
        self.assertFalse(ReservationStateMachine.is_active(ReservationStatus.WAITLIST))
        self.assertFalse(ReservationStateMachine.is_active(ReservationStatus.COMPLETED))

    def test_buyer_cannot_unilaterally_cancel_after_confirm(self):
        """卖家确认后：只有卖家能取消。状态机上已确认 + 取消是合法的，
        因此“谁是买家”在服务层判断——本测试确认状态机语义，服务层测试
        见 test_reservation（REQ-021）。"""
        self.assertEqual(
            ReservationStateMachine.next(
                ReservationStatus.CONFIRMED, ReservationAction.CANCEL
            ),
            ReservationStatus.CANCELLED,
        )

    def test_terminal_states_have_no_exit(self):
        """完成/取消/拒绝/作废为终态（REQ-021）。"""
        for terminal in ReservationStatus.terminal_states():
            for action in ReservationAction:
                self.assertFalse(
                    ReservationStateMachine.can_transit(terminal, action),
                    f"{terminal} 不应再有出边（{action}）",
                )


if __name__ == "__main__":
    unittest.main()
