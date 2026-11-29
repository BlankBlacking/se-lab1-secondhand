# -*- coding: utf-8 -*-
"""查询与统计单元测试：角色可见范围、组合条件、统计口径（REQ-008、REQ-016）。"""

from __future__ import annotations

import unittest

from secondhand.domain.enums import GoodsStatus
from secondhand.domain.errors import NotFoundError, PermissionDeniedError, ValidationError
from tests.helpers import SecondhandTestCase, publish_goods, register


class SearchTest(SecondhandTestCase):
    """REQ-008：按关键词、分类、价格和状态组合查询。"""

    def test_keyword_category_price_filters(self):
        """四类条件组合过滤。"""
        seller = self.world.new_context()
        register(seller, "q_seller", "13800081001")
        publish_goods(seller, self.admin, title="Python 编程书", price="25.00",
                      category_id=2)
        publish_goods(seller, self.admin, title="Java 编程书", price="30.00",
                      category_id=2)
        publish_goods(seller, self.admin, title="无线鼠标", price="19.90",
                      category_id=1)
        visitor = self.world.new_context()  # 未登录访客
        all_goods = visitor.facade.search()
        self.assertEqual(len(all_goods), 3)
        by_keyword = visitor.facade.search(keyword="编程书")
        self.assertEqual(len(by_keyword), 2)
        by_category = visitor.facade.search(category_id=1)
        self.assertEqual(len(by_category), 1)
        by_price = visitor.facade.search(price_min="20", price_max="26")
        self.assertEqual(len(by_price), 1)
        self.assertEqual(by_price[0]["title"], "Python 编程书")

    def test_price_range_invalid_rejected(self):
        """下限大于上限时拒绝查询（REQ-008）。"""
        visitor = self.world.new_context()
        with self.assertRaises(ValidationError):
            visitor.facade.search(price_min="50", price_max="10")

    def test_role_visibility(self):
        """访客/买家只能看已发布；用户按非已发布状态只能看自己的；管理员看全部（REQ-008）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "vis_seller", "13800081002")
        register(buyer, "vis_buyer", "13800081003")
        draft = seller.facade.save_draft(
            title="可见性草稿", description="", price="1.00", category_id=1
        )
        # 买家按草稿状态查询 → 只能看到自己的草稿（自己名下没有 → 空列表）
        self.assertEqual(buyer.facade.search(status=GoodsStatus.DRAFT), [])
        # 卖家按草稿状态查询 → 只能看到自己的
        own_drafts = seller.facade.search(status=GoodsStatus.DRAFT)
        self.assertEqual([g["id"] for g in own_drafts], [draft["id"]])
        # 管理员可以看到全部草稿
        admin_drafts = self.admin.facade.search(status=GoodsStatus.DRAFT)
        self.assertTrue(any(g["id"] == draft["id"] for g in admin_drafts))
        # 访客查询草稿 → 拒绝（未登录，不能按非已发布状态查询）
        visitor = self.world.new_context()
        with self.assertRaises(PermissionDeniedError):
            visitor.facade.search(status=GoodsStatus.DRAFT)

    def test_reserved_goods_available_to_signed_in_waitlist_buyers(self):
        """登录买家可主动找到候补商品，访客和默认搜索仍只展示已发布。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        other = self.world.new_context()
        register(seller, "rv_seller", "13800081004")
        register(buyer, "rv_buyer", "13800081005")
        register(other, "rv_other", "13800081006")
        goods_id = publish_goods(seller, self.admin, title="已约商品")
        buyer.facade.reserve(goods_id)
        self.assertEqual(other.facade.search(), [])
        self.assertEqual([row["id"] for row in other.facade.search(status=GoodsStatus.RESERVED)],
                         [goods_id])
        self.assertEqual(buyer.facade.goods_detail(goods_id)["id"], goods_id)
        self.assertEqual(seller.facade.goods_detail(goods_id)["id"], goods_id)
        self.assertEqual(other.facade.goods_detail(goods_id)["id"], goods_id)
        visitor = self.world.new_context()
        with self.assertRaises(NotFoundError):
            visitor.facade.goods_detail(goods_id)
        with self.assertRaises(PermissionDeniedError):
            visitor.facade.search(status=GoodsStatus.RESERVED)


class StatsTest(SecondhandTestCase):
    """REQ-016：按分类和交易完成情况统计。"""

    def test_stats_counts(self):
        """已发布数量与近 30 天完成数量统计正确，空分类显示 0。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "st_seller", "13800082001")
        register(buyer, "st_buyer", "13800082002")
        goods1 = publish_goods(seller, self.admin, title="统计一", category_id=1)
        goods2 = publish_goods(seller, self.admin, title="统计二", category_id=1)
        publish_goods(seller, self.admin, title="统计三", category_id=2)
        result = buyer.facade.reserve(goods1)
        seller.facade.confirm_reservation(result["reservation_id"])
        buyer.facade.complete_reservation(result["reservation_id"])
        rows = {row["category_id"]: row for row in self.admin.facade.stats()}
        self.assertEqual(rows[1]["published"], 1)  # 已发布 1（另一件已交易完成）
        self.assertEqual(rows[1]["completed_30d"], 1)
        self.assertEqual(rows[2]["published"], 1)
        self.assertEqual(rows[3]["published"], 0)  # 空分类显示 0，不消失
        # 草稿/待审核不计入已发布
        self.assertEqual(len(rows), 3)

    def test_stats_admin_only(self):
        """普通用户不能查询统计（REQ-002）。"""
        ctx = self.world.new_context()
        register(ctx, "st_user", "13800082003")
        with self.assertRaises(PermissionDeniedError):
            ctx.facade.stats()


if __name__ == "__main__":
    unittest.main()
