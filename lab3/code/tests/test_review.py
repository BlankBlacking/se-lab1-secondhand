# -*- coding: utf-8 -*-
"""评价与综合评分单元测试（REQ-025、REQ-026）。"""

from __future__ import annotations

import unittest

from secondhand.domain.errors import (
    ConflictError,
    IllegalTransitionError,
    PermissionDeniedError,
    ValidationError,
)
from tests.helpers import SecondhandTestCase, publish_goods, register


class ReviewTest(SecondhandTestCase):
    """REQ-025：交易完成后双方互评。"""

    def test_both_sides_review(self):
        """双方各评价一次成功。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "rv_seller", "13800071001")
        register(buyer, "rv_buyer", "13800071002")
        goods_id = publish_goods(seller, self.admin, title="互评商品")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        buyer.facade.complete_reservation(result["reservation_id"])
        buyer.facade.review(result["reservation_id"], 5, "好评")
        seller.facade.review(result["reservation_id"], 4, "买家人不错")
        self.assertEqual(
            buyer.facade.user_card(buyer.facade.current_user.id)["credit_text"], "4.0"
        )

    def test_review_before_complete_rejected(self):
        """交易未完成时评价被拒绝（REQ-025）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "pc_seller", "13800071003")
        register(buyer, "pc_buyer", "13800071004")
        goods_id = publish_goods(seller, self.admin, title="未完成评价")
        result = buyer.facade.reserve(goods_id)
        with self.assertRaises(IllegalTransitionError):
            buyer.facade.review(result["reservation_id"], 5)

    def test_duplicate_review_rejected(self):
        """同一方对同一交易重复评价被拒绝（REQ-025）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "dr_seller", "13800071005")
        register(buyer, "dr_buyer", "13800071006")
        goods_id = publish_goods(seller, self.admin, title="重复评价")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        buyer.facade.complete_reservation(result["reservation_id"])
        buyer.facade.review(result["reservation_id"], 5)
        with self.assertRaises(ConflictError):
            buyer.facade.review(result["reservation_id"], 4)

    def test_outside_review_rejected(self):
        """非交易双方评价被拒绝（REQ-025）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        stranger = self.world.new_context()
        register(seller, "os_seller", "13800071007")
        register(buyer, "os_buyer", "13800071008")
        register(stranger, "os_stranger", "13800071009")
        goods_id = publish_goods(seller, self.admin, title="外人评价")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        buyer.facade.complete_reservation(result["reservation_id"])
        with self.assertRaises(PermissionDeniedError):
            stranger.facade.review(result["reservation_id"], 1)

    def test_invalid_score_rejected(self):
        """评分必须是 1～5 的整数（REQ-025）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "is_seller", "13800071010")
        register(buyer, "is_buyer", "13800071011")
        goods_id = publish_goods(seller, self.admin, title="非法评分")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        buyer.facade.complete_reservation(result["reservation_id"])
        for bad in (0, 6, -1):
            with self.assertRaises(ValidationError):
                buyer.facade.review(result["reservation_id"], bad)


class CreditTest(SecondhandTestCase):
    """REQ-026：综合评分算术平均，无评价显示“无”。"""

    def test_no_review_shows_none(self):
        """从未收到评价的用户显示“无”，不显示 0 分。"""
        ctx = self.world.new_context()
        user = register(ctx, "new_face", "13800072001")
        self.assertEqual(ctx.facade.credit_text(user.id), "无")
        card = ctx.facade.user_card(user.id)
        self.assertEqual(card["credit_text"], "无")

    def test_average_with_one_decimal(self):
        """5 分 + 3 分 → 综合评分 4.0（REQ-026 验收口径）。"""
        seller = self.world.new_context()
        buyer1 = self.world.new_context()
        buyer2 = self.world.new_context()
        register(seller, "avg_seller", "13800072002")
        register(buyer1, "avg_buyer1", "13800072003")
        register(buyer2, "avg_buyer2", "13800072004")
        for buyer, title in ((buyer1, "第一次"), (buyer2, "第二次")):
            goods_id = publish_goods(seller, self.admin, title=title)
            result = buyer.facade.reserve(goods_id)
            seller.facade.confirm_reservation(result["reservation_id"])
            buyer.facade.complete_reservation(result["reservation_id"])
            score = 5 if buyer is buyer1 else 3
            buyer.facade.review(result["reservation_id"], score)
        seller_user = seller.auth_service.get_user(seller.facade.current_user.id)
        self.assertEqual(seller.facade.credit_text(seller_user.id), "4.0")

    def test_rating_refreshed_immediately(self):
        """新评价保存后综合评分立即重算（REQ-026）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "fresh_seller", "13800072005")
        register(buyer, "fresh_buyer", "13800072006")
        goods_id = publish_goods(seller, self.admin, title="即时刷新")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        buyer.facade.complete_reservation(result["reservation_id"])
        buyer.facade.review(result["reservation_id"], 5)
        goods_card = buyer.facade.goods_detail(goods_id)
        self.assertEqual(goods_card["seller_credit_text"], "5.0")


if __name__ == "__main__":
    unittest.main()
