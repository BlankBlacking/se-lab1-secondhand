# -*- coding: utf-8 -*-
"""候补队列单元测试：顺位、递补、前移、失效与重复加入（REQ-030）。"""

from __future__ import annotations

import unittest

from secondhand.domain.enums import GoodsStatus
from secondhand.domain.errors import ConflictError, IllegalTransitionError
from tests.helpers import SecondhandTestCase, publish_goods, register


class WaitlistTest(SecondhandTestCase):
    """REQ-030：候补队列与自动递补。"""

    def _setup_queue(self):
        """三名买家先后候补一件商品，返回各角色与编号。"""
        seller = self.world.new_context()
        buyer1 = self.world.new_context()
        buyer2 = self.world.new_context()
        buyer3 = self.world.new_context()
        register(seller, "wl_seller", "13800061001")
        register(buyer1, "wl_buyer1", "13800061002")
        register(buyer2, "wl_buyer2", "13800061003")
        register(buyer3, "wl_buyer3", "13800061004")
        goods_id = publish_goods(seller, self.admin, title="候补商品")
        first = buyer1.facade.reserve(goods_id)
        second = buyer2.facade.reserve(goods_id)
        third = buyer3.facade.reserve(goods_id)
        return seller, buyer1, buyer2, buyer3, goods_id, first, second, third

    def test_positions_unique_and_continuous(self):
        """顺位 1、2、3 唯一且连续（REQ-030）。"""
        *_, first, second, third = self._setup_queue()
        self.assertEqual(first["kind"], "reserved")
        self.assertEqual(second["position"], 1)
        self.assertEqual(third["position"], 2)

    def test_duplicate_waitlist_rejected(self):
        """同一买家不能重复加入候补（REQ-030）。"""
        seller = self.world.new_context()
        buyer1 = self.world.new_context()
        buyer2 = self.world.new_context()
        register(seller, "dup_seller", "13800061005")
        register(buyer1, "dup_buyer1", "13800061006")
        register(buyer2, "dup_buyer2", "13800061007")
        goods_id = publish_goods(seller, self.admin, title="重复候补")
        buyer1.facade.reserve(goods_id)
        buyer2.facade.reserve(goods_id)
        with self.assertRaises(ConflictError):
            buyer2.facade.reserve(goods_id)

    def test_cancel_promotes_first_and_shifts(self):
        """取消当前预约 → 第一顺位递补为有效预约，其余顺位前移（REQ-030、REQ-035）。"""
        seller, buyer1, buyer2, buyer3, goods_id, first, second, third = (
            self._setup_queue()
        )
        buyer1.facade.cancel_reservation(first["reservation_id"])
        # 买家二：候补中 → 待卖家确认，顺位清空
        reservations2 = {
            r["id"]: r for r in buyer2.facade.my_reservations()
        }
        self.assertEqual(
            reservations2[second["reservation_id"]]["status_label"], "待卖家确认"
        )
        self.assertIsNone(reservations2[second["reservation_id"]]["position"])
        # 买家三：顺位前移为 1
        reservations3 = {
            r["id"]: r for r in buyer3.facade.my_reservations()
        }
        self.assertEqual(reservations3[third["reservation_id"]]["position"], 1)
        # 商品保持已预约
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.RESERVED.value
        )
        # 递补后双方可看联系方式
        contact = buyer2.facade.contact_of(second["reservation_id"])
        self.assertEqual(contact["phone"], "13800061001")

    def test_contact_invisible_before_promotion(self):
        """递补前候补者与卖家互相不可见（REQ-024、REQ-030）。"""
        seller, _buyer1, buyer2, _buyer3, _goods_id, _first, second, _third = (
            self._setup_queue()
        )
        with self.assertRaises(Exception):
            buyer2.facade.contact_of(second["reservation_id"])
        with self.assertRaises(Exception):
            seller.facade.contact_of(second["reservation_id"])

    def test_explicit_waitlist_after_stale_reservation_keeps_contact_private(self):
        """旧页面不会静默入队；递补成功后才向卖家展示补充联系方式。"""
        seller = self.world.new_context()
        first = self.world.new_context()
        second = self.world.new_context()
        register(seller, "queue_seller", "13800061201")
        register(first, "queue_first", "13800061202")
        register(second, "queue_second", "13800061203")
        goods_id = publish_goods(seller, self.admin)
        active_id = first.facade.reserve(goods_id)["reservation_id"]
        with self.assertRaisesRegex(ConflictError, "已有一条有效预约"):
            first.facade.reserve(goods_id)
        with self.assertRaisesRegex(ConflictError, "已预约"):
            second.facade.reserve(goods_id, "QQ 2345", request_id="queue-form",
                                  expected_status=GoodsStatus.PUBLISHED)
        self.assertEqual(second.facade.my_reservations(), [])
        result = second.facade.reserve(goods_id, "QQ 2345", request_id="queue-form",
                                       expected_status=GoodsStatus.RESERVED)
        self.assertEqual(result["position"], 1)
        reservation_id = result["reservation_id"]
        self.assertEqual(second.facade.reserve(goods_id, "QQ 2345", request_id="queue-form"),
                         result)
        queue = {row["id"]: row for row in seller.facade.received_reservations()}
        self.assertEqual(queue[reservation_id]["extra_contact"], "")
        with self.assertRaises(IllegalTransitionError):
            seller.facade.contact_of(reservation_id)
        seller.facade.confirm_reservation(active_id)
        seller.facade.cancel_reservation(active_id)
        self.assertEqual(seller.facade.contact_of(reservation_id)["extra_contact"], "QQ 2345")

    def test_refuse_promotes(self):
        """卖家拒绝 → 候补同样递补（REQ-010、REQ-030）。"""
        seller, buyer1, buyer2, _buyer3, _goods_id, first, second, _third = (
            self._setup_queue()
        )
        seller.facade.refuse_reservation(first["reservation_id"])
        reservations2 = {r["id"]: r for r in buyer2.facade.my_reservations()}
        self.assertEqual(
            reservations2[second["reservation_id"]]["status_label"], "待卖家确认"
        )

    def test_empty_queue_releases_goods(self):
        """无候补时预约失效 → 商品回已发布（REQ-035）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "eq_seller", "13800061008")
        register(buyer, "eq_buyer", "13800061009")
        goods_id = publish_goods(seller, self.admin, title="空队列商品")
        result = buyer.facade.reserve(goods_id)
        buyer.facade.cancel_reservation(result["reservation_id"])
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.PUBLISHED.value
        )

    def test_void_waitlist_on_complete(self):
        """交易完成时整条候补队列作废（REQ-030）。"""
        seller, buyer1, buyer2, buyer3, _goods_id, first, second, third = (
            self._setup_queue()
        )
        seller.facade.confirm_reservation(first["reservation_id"])
        buyer1.facade.complete_reservation(first["reservation_id"])
        reservations2 = {r["id"]: r for r in buyer2.facade.my_reservations()}
        reservations3 = {r["id"]: r for r in buyer3.facade.my_reservations()}
        self.assertEqual(reservations2[second["reservation_id"]]["status_label"], "已作废")
        self.assertEqual(reservations3[third["reservation_id"]]["status_label"], "已作废")


if __name__ == "__main__":
    unittest.main()
