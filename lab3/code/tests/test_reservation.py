# -*- coding: utf-8 -*-
"""预约模块单元测试：预约/取消/拒绝/确认/完成、幂等、联系方式（REQ-009～013、020、021、024、035）。"""

from __future__ import annotations

import json
import unittest

from secondhand.domain.enums import GoodsStatus, ReservationStatus
from secondhand.domain.errors import (
    ConflictError,
    IllegalTransitionError,
    NotFoundError,
    PermissionDeniedError,
)
from tests.helpers import SecondhandTestCase, publish_goods, register


class ReserveTest(SecondhandTestCase):
    """REQ-009、REQ-012：发起预约与有效预约唯一。"""

    def test_reserve_success(self):
        """预约成功后商品变已预约，双方可看联系方式。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "r_seller", "13800051001")
        register(buyer, "r_buyer", "13800051002")
        goods_id = publish_goods(seller, self.admin, title="可约商品")
        result = buyer.facade.reserve(goods_id, extra_contact="QQ 12345")
        self.assertEqual(result["kind"], "reserved")
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.RESERVED.value
        )
        contact = buyer.facade.contact_of(result["reservation_id"])
        self.assertEqual(contact["phone"], "13800051001")
        # 卖方看买方：默认手机号 + 另填联系方式
        contact_seller = seller.facade.contact_of(result["reservation_id"])
        self.assertEqual(contact_seller["phone"], "13800051002")
        self.assertEqual(contact_seller["extra_contact"], "QQ 12345")

    def test_cannot_reserve_own_goods(self):
        """不能预约自己发布的商品（REQ-002）。"""
        seller = self.world.new_context()
        register(seller, "self_seller", "13800051003")
        goods_id = publish_goods(seller, self.admin, title="自卖商品")
        with self.assertRaises(ConflictError):
            seller.facade.reserve(goods_id)

    def test_contact_required_to_reserve(self):
        """任一方未填联系方式时拒绝预约（REQ-009）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "ct_seller", "13800051004")
        register(buyer, "ct_buyer", "13800051005")
        goods_id = publish_goods(seller, self.admin, title="无联系方式商品")
        # 直接把卖家手机号清掉（绕过正常流程，模拟未完善资料）
        seller.db.execute("UPDATE user SET phone = NULL WHERE id = ?",
                          (seller.facade.current_user.id,))
        with self.assertRaises(ConflictError):
            buyer.facade.reserve(goods_id)

    def test_cannot_reserve_wrong_status(self):
        """非已发布状态不能预约（REQ-009 异常口径）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "ws_seller", "13800051006")
        register(buyer, "ws_buyer", "13800051007")
        goods = seller.facade.save_draft(
            title="草稿商品", description="", price="3.00", category_id=1
        )
        with self.assertRaises(IllegalTransitionError):
            buyer.facade.reserve(goods["id"])

    def test_unique_active_reservation_at_db_level(self):
        """数据库兜底：部分唯一索引保证同一商品最多一条有效预约（REQ-012）。"""
        seller = self.world.new_context()
        buyer1 = self.world.new_context()
        register(seller, "uq_seller", "13800051008")
        register(buyer1, "uq_buyer1", "13800051009")
        goods_id = publish_goods(seller, self.admin, title="唯一约束商品")
        result = buyer1.facade.reserve(goods_id)
        with self.assertRaises(Exception) as caught:
            self.world.admin.db.execute(
                "INSERT INTO reservation (goods_id, buyer_id, status, position,"
                " extra_contact, request_id, created_at)"
                " VALUES (?, ?, 'waiting_confirm', NULL, NULL, 'raw-insert-1',"
                " '2026-11-17T12:00:00')",
                (goods_id, buyer1.facade.current_user.id),
            )
        self.assertIn("UNIQUE", str(caught.exception))
        self.assertEqual(result["kind"], "reserved")


class IdempotencyTest(SecondhandTestCase):
    """REQ-013：重复提交回放首次结果。"""

    def test_replay_same_request(self):
        """同一 requestId 重放返回首次结果，不新增预约。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "idem_seller", "13800052001")
        register(buyer, "idem_buyer", "13800052002")
        goods_id = publish_goods(seller, self.admin, title="幂等商品")
        request_id = "fixed-request-001"
        first = buyer.reservation_service.reserve(
            buyer.facade.current_user.id, goods_id, "", request_id
        )
        replay = buyer.reservation_service.reserve(
            buyer.facade.current_user.id, goods_id, "", request_id
        )
        self.assertEqual(first["reservation_id"], replay["reservation_id"])
        self.assertEqual(first["kind"], replay["kind"])
        rows = buyer.db.query_all(
            "SELECT COUNT(*) AS n FROM reservation WHERE request_id = ?",
            (request_id,),
        )
        self.assertEqual(int(rows[0]["n"]), 1)

    def test_stale_page_action_rejected(self):
        """旧页面操作：按当前状态拒绝（REQ-013）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "stale_seller", "13800052003")
        register(buyer, "stale_buyer", "13800052004")
        goods_id = publish_goods(seller, self.admin, title="旧页面商品")
        result = buyer.facade.reserve(goods_id)
        # 卖家已确认后，买家再点“取消”（旧页面）→ 拒绝
        seller.facade.confirm_reservation(result["reservation_id"])
        with self.assertRaises(PermissionDeniedError):
            buyer.facade.cancel_reservation(result["reservation_id"])


class CancelRefuseTest(SecondhandTestCase):
    """REQ-010、REQ-021、REQ-035：取消/拒绝/确认后取消。"""

    def test_buyer_cancel_before_confirm(self):
        """待确认时买家可取消，商品回已发布（REQ-010、REQ-035）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "c_seller", "13800053001")
        register(buyer, "c_buyer", "13800053002")
        goods_id = publish_goods(seller, self.admin, title="取消商品")
        result = buyer.facade.reserve(goods_id)
        buyer.facade.cancel_reservation(result["reservation_id"])
        self.assertEqual(
            buyer.facade.my_reservations()[0]["status_label"], "已取消"
        )
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.PUBLISHED.value
        )
        # 取消后双方联系方式不可见
        with self.assertRaises(IllegalTransitionError):
            buyer.facade.contact_of(result["reservation_id"])

    def test_seller_refuse_before_confirm(self):
        """待确认时卖家可拒绝（REQ-010）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "f_seller", "13800053003")
        register(buyer, "f_buyer", "13800053004")
        goods_id = publish_goods(seller, self.admin, title="拒绝商品")
        result = buyer.facade.reserve(goods_id)
        seller.facade.refuse_reservation(result["reservation_id"])
        self.assertEqual(
            seller.facade.received_reservations()[0]["status_label"], "已拒绝"
        )
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.PUBLISHED.value
        )

    def test_buyer_cannot_cancel_after_confirm(self):
        """卖家确认后买家不能单方取消（REQ-021）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "lc_seller", "13800053005")
        register(buyer, "lc_buyer", "13800053006")
        goods_id = publish_goods(seller, self.admin, title="锁定取消")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        with self.assertRaises(PermissionDeniedError):
            buyer.facade.cancel_reservation(result["reservation_id"])

    def test_seller_cancel_after_confirm(self):
        """卖家确认后卖家可取消，商品回已发布（REQ-021、REQ-035）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "sc_seller", "13800053007")
        register(buyer, "sc_buyer", "13800053008")
        goods_id = publish_goods(seller, self.admin, title="卖家取消")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        seller.facade.cancel_reservation(result["reservation_id"])
        self.assertEqual(
            seller.facade.received_reservations()[0]["status_label"], "已取消"
        )
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.PUBLISHED.value
        )
        # 有效预约数归零
        active = seller.reservation_repo.find_active(goods_id)
        self.assertIsNone(active)

    def test_third_party_cannot_cancel(self):
        """非买卖双方不能取消（REQ-002）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        stranger = self.world.new_context()
        register(seller, "tp_seller", "13800053009")
        register(buyer, "tp_buyer", "13800053010")
        register(stranger, "tp_stranger", "13800053011")
        goods_id = publish_goods(seller, self.admin, title="第三方商品")
        result = buyer.facade.reserve(goods_id)
        with self.assertRaises(PermissionDeniedError):
            stranger.facade.cancel_reservation(result["reservation_id"])


class ConfirmCompleteTest(SecondhandTestCase):
    """REQ-011、REQ-021：确认与完成。"""

    def test_confirm_then_complete(self):
        """确认 → 完成 的完整链路，完成后不能再改变。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "cc_seller", "13800054001")
        register(buyer, "cc_buyer", "13800054002")
        goods_id = publish_goods(seller, self.admin, title="完成商品")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"], "微信 xyz")
        self.assertEqual(
            buyer.facade.my_reservations()[0]["status_label"], "已确认"
        )
        buyer.facade.complete_reservation(result["reservation_id"])
        self.assertEqual(
            buyer.facade.my_reservations()[0]["status_label"], "已完成"
        )
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.COMPLETED.value
        )
        # 终态：双方都不能再改变
        with self.assertRaises(IllegalTransitionError):
            seller.facade.cancel_reservation(result["reservation_id"])
        with self.assertRaises(IllegalTransitionError):
            buyer.facade.cancel_reservation(result["reservation_id"])

    def test_complete_without_confirm_rejected(self):
        """卖家未确认时买家直接完成 → 拒绝（REQ-011 异常口径）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "nc_seller", "13800054003")
        register(buyer, "nc_buyer", "13800054004")
        goods_id = publish_goods(seller, self.admin, title="跳过确认")
        result = buyer.facade.reserve(goods_id)
        with self.assertRaises(IllegalTransitionError):
            buyer.facade.complete_reservation(result["reservation_id"])

    def test_non_seller_cannot_confirm(self):
        """非卖家确认被拒绝（REQ-002）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "nsc_seller", "13800054005")
        register(buyer, "nsc_buyer", "13800054006")
        goods_id = publish_goods(seller, self.admin, title="越权确认")
        result = buyer.facade.reserve(goods_id)
        with self.assertRaises(PermissionDeniedError):
            buyer.facade.confirm_reservation(result["reservation_id"])

    def test_repeated_confirm_rejected(self):
        """重复确认被拒绝（REQ-011 异常口径）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "rc_seller", "13800054007")
        register(buyer, "rc_buyer", "13800054008")
        goods_id = publish_goods(seller, self.admin, title="重复确认")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        with self.assertRaises(IllegalTransitionError):
            seller.facade.confirm_reservation(result["reservation_id"])


class ContactTest(SecondhandTestCase):
    """REQ-024：联系方式可见性实时判定。"""

    def test_invisible_before_and_after(self):
        """未预约成功、预约失效后均不可见；第三人不可见。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        stranger = self.world.new_context()
        register(seller, "v_seller", "13800055001")
        register(buyer, "v_buyer", "13800055002")
        register(stranger, "v_stranger", "13800055003")
        goods_id = publish_goods(seller, self.admin, title="可见性商品")
        result = buyer.facade.reserve(goods_id)
        with self.assertRaises(PermissionDeniedError):
            stranger.facade.contact_of(result["reservation_id"])
        buyer.facade.cancel_reservation(result["reservation_id"])
        with self.assertRaises(IllegalTransitionError):
            buyer.facade.contact_of(result["reservation_id"])
        with self.assertRaises(IllegalTransitionError):
            seller.facade.contact_of(result["reservation_id"])

    def test_reservation_not_found(self):
        """预约不存在时报错。"""
        ctx = self.world.new_context()
        register(ctx, "nf_user", "13800055004")
        with self.assertRaises(NotFoundError):
            ctx.facade.contact_of(999999)


if __name__ == "__main__":
    unittest.main()
