# -*- coding: utf-8 -*-
"""商品模块单元测试：草稿/审核/下架/修改/分类调整/违规下架（REQ-003～007、014、022、027～029）。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from secondhand.domain.enums import GoodsStatus
from secondhand.domain.errors import (
    ConflictError,
    IllegalTransitionError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from tests.helpers import SecondhandTestCase, publish_goods, register


def _make_image(tmp_dir: str, name: str, size: int = 1024) -> str:
    """造一个指定大小的假图片文件。"""
    path = Path(tmp_dir) / name
    path.write_bytes(b"\x00" * size)
    return str(path)


class DraftTest(SecondhandTestCase):
    """REQ-003：草稿保存与可见性。"""

    def test_draft_only_visible_to_owner(self):
        """草稿只对发布者本人可见，其他用户按不存在处理（REQ-003）。"""
        seller = self.world.new_context()
        register(seller, "draft_seller", "13800041001")
        goods = seller.facade.save_draft(
            title="草稿商品", description="无", price="5.00", category_id=1
        )
        self.assertEqual(goods["status_label"], "草稿")
        other = self.world.new_context()
        register(other, "draft_other", "13800041002")
        with self.assertRaises(NotFoundError):
            other.facade.goods_detail(goods["id"])
        # 卖家本人可见
        self.assertEqual(seller.facade.goods_detail(goods["id"])["id"], goods["id"])

    def test_illegal_price_rejected(self):
        """价格 ≤0 或超过两位小数拒绝保存，商品状态不变（REQ-014）。"""
        seller = self.world.new_context()
        register(seller, "price_seller", "13800041003")
        for bad_price in ("0", "-1", "10.999", "abc", ""):
            with self.assertRaises(ValidationError):
                seller.facade.save_draft(
                    title="坏价格", description="", price=bad_price, category_id=1
                )
        self.assertEqual(seller.facade.my_goods(), [])

    def test_valid_price_with_two_decimals(self):
        """两位小数价格正常保存为分（REQ-014）。"""
        seller = self.world.new_context()
        register(seller, "ok_price_seller", "13800041004")
        goods = seller.facade.save_draft(
            title="好价格", description="", price="25.50", category_id=1
        )
        self.assertEqual(goods["price_cents"], 2550)
        self.assertEqual(goods["price_text"], "25.50")

    def test_disabled_category_not_selectable(self):
        """停用分类不可再被卖家选择（REQ-028）。"""
        seller = self.world.new_context()
        register(seller, "cat_seller", "13800041005")
        self.admin.facade.set_category_enabled(1, False)
        with self.assertRaises(ValidationError):
            seller.facade.save_draft(
                title="停用分类商品", description="", price="1.00", category_id=1
            )

    def test_image_rules(self):
        """图片数量/大小/格式规则（REQ-027）。"""
        seller = self.world.new_context()
        register(seller, "img_seller", "13800041006")
        with tempfile.TemporaryDirectory() as tmp:
            jpg = _make_image(tmp, "a.jpg")
            png = _make_image(tmp, "b.png")
            big = _make_image(tmp, "big.jpg", size=5 * 1024 * 1024 + 1)
            webp = _make_image(tmp, "c.webp")
            # 超 12 张拒绝
            too_many = [jpg] * 13
            with self.assertRaises(ValidationError):
                seller.facade.save_draft(
                    title="图片太多", description="", price="1.00",
                    category_id=1, image_paths=too_many,
                )
            # 超 5MB 拒绝
            with self.assertRaises(ValidationError):
                seller.facade.save_draft(
                    title="图片太大", description="", price="1.00",
                    category_id=1, image_paths=[big],
                )
            # 非 jpg/png 拒绝
            with self.assertRaises(ValidationError):
                seller.facade.save_draft(
                    title="图片格式", description="", price="1.00",
                    category_id=1, image_paths=[webp],
                )
            # 12 张合法图片成功
            goods = seller.facade.save_draft(
                title="正好十二张", description="", price="1.00",
                category_id=1, image_paths=[jpg, png] + [jpg] * 10,
            )
            self.assertEqual(len(goods["images"]), 12)


class AuditFlowTest(SecondhandTestCase):
    """REQ-004：提交审核、通过、驳回、撤回。"""

    def test_full_audit_flow(self):
        """草稿 → 待审核 → 已发布。"""
        seller = self.world.new_context()
        register(seller, "audit_seller", "13800042001")
        goods = seller.facade.save_draft(
            title="审核商品", description="", price="3.00", category_id=1
        )
        seller.facade.submit_for_review(goods["id"])
        pending = seller.facade.goods_detail(goods["id"])
        self.assertEqual(pending["status"], GoodsStatus.PENDING.value)
        self.admin.facade.approve(goods["id"])
        published = seller.facade.goods_detail(goods["id"])
        self.assertEqual(published["status"], GoodsStatus.PUBLISHED.value)

    def test_reject_requires_reason_and_back_to_draft(self):
        """驳回必须填原因，商品回草稿且原因可查（REQ-004）。"""
        seller = self.world.new_context()
        register(seller, "reject_seller", "13800042002")
        goods = seller.facade.save_draft(
            title="被驳回商品", description="", price="3.00", category_id=1
        )
        seller.facade.submit_for_review(goods["id"])
        with self.assertRaises(ValidationError):
            self.admin.facade.reject(goods["id"], "  ")
        self.admin.facade.reject(goods["id"], "图片与描述不符")
        detail = seller.facade.goods_detail(goods["id"])
        self.assertEqual(detail["status"], GoodsStatus.DRAFT.value)
        self.assertEqual(detail["reject_reason"], "图片与描述不符")

    def test_withdraw_during_pending(self):
        """待审核期间可撤回为草稿（REQ-004）。"""
        seller = self.world.new_context()
        register(seller, "withdraw_seller", "13800042003")
        goods = seller.facade.save_draft(
            title="撤回商品", description="", price="3.00", category_id=1
        )
        seller.facade.submit_for_review(goods["id"])
        seller.facade.withdraw(goods["id"])
        self.assertEqual(
            seller.facade.goods_detail(goods["id"])["status"], GoodsStatus.DRAFT.value
        )

    def test_cannot_edit_during_pending(self):
        """待审核期间不能修改内容（REQ-004）。"""
        seller = self.world.new_context()
        register(seller, "pending_seller", "13800042004")
        goods = seller.facade.save_draft(
            title="待审商品", description="", price="3.00", category_id=1
        )
        seller.facade.submit_for_review(goods["id"])
        with self.assertRaises(IllegalTransitionError):
            seller.facade.save_draft(
                title="改名", description="", price="3.00", category_id=1,
                goods_id=goods["id"],
            )

    def test_cannot_skip_review(self):
        """商品不能跳过审核直接发布（REQ-004）：没有直接发布入口，
        只能通过 approve（管理员）改变到已发布。"""
        seller = self.world.new_context()
        register(seller, "skip_seller", "13800042005")
        goods = seller.facade.save_draft(
            title="跳过审核", description="", price="3.00", category_id=1
        )
        with self.assertRaises(PermissionDeniedError):
            seller.facade.approve(goods["id"])

    def test_non_seller_cannot_operate(self):
        """只能操作自己发布的商品（REQ-002）。"""
        seller = self.world.new_context()
        other = self.world.new_context()
        register(seller, "owner_seller", "13800042006")
        register(other, "intruder", "13800042007")
        goods = seller.facade.save_draft(
            title="别人的商品", description="", price="3.00", category_id=1
        )
        with self.assertRaises(PermissionDeniedError):
            other.facade.submit_for_review(goods["id"])


class ShelfTest(SecondhandTestCase):
    """REQ-006、REQ-007、REQ-022、REQ-029：下架、违规下架、修改重审、分类调整。"""

    def test_off_shelf_published_without_reservation(self):
        """无有效预约的已发布商品可下架。"""
        seller = self.world.new_context()
        register(seller, "shelf_seller", "13800043001")
        goods_id = publish_goods(seller, self.admin, title="下架商品")
        seller.facade.off_shelf(goods_id)
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"],
            GoodsStatus.OFF_SHELF.value,
        )

    def test_off_shelf_with_reservation_rejected(self):
        """有有效预约的商品不能下架（REQ-006）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "shelf_seller2", "13800043002")
        register(buyer, "shelf_buyer", "13800043003")
        goods_id = publish_goods(seller, self.admin, title="被预约商品")
        buyer.facade.reserve(goods_id)
        with self.assertRaises(IllegalTransitionError):
            seller.facade.off_shelf(goods_id)

    def test_modify_published_returns_to_pending(self):
        """已发布商品改价格/描述/图片后重新审核（REQ-022）。"""
        seller = self.world.new_context()
        register(seller, "modify_seller", "13800043004")
        goods_id = publish_goods(seller, self.admin, title="改价商品", price="10.00")
        detail = seller.facade.goods_detail(goods_id)
        seller.facade.modify_published(
            goods_id, detail["title"], detail["description"], "9.50",
            detail["category_id"],
        )
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.PENDING.value
        )
        # 只改图片也要重审
        goods2 = publish_goods(seller, self.admin, title="改图商品", price="10.00")
        detail2 = seller.facade.goods_detail(goods2)
        with tempfile.TemporaryDirectory() as tmp:
            image = _make_image(tmp, "new.jpg")
            seller.facade.modify_published(
                goods2, detail2["title"], detail2["description"],
                detail2["price_text"], detail2["category_id"], [image],
            )
        self.assertEqual(
            seller.facade.goods_detail(goods2)["status"], GoodsStatus.PENDING.value
        )

    def test_modify_with_reservation_rejected(self):
        """有有效预约时修改被拒绝（REQ-022）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "modify_seller2", "13800043005")
        register(buyer, "modify_buyer", "13800043006")
        goods_id = publish_goods(seller, self.admin, title="锁定商品", price="10.00")
        buyer.facade.reserve(goods_id)
        detail = seller.facade.goods_detail(goods_id)
        with self.assertRaises(IllegalTransitionError):
            seller.facade.modify_published(
                goods_id, detail["title"], detail["description"], "9.00",
                detail["category_id"],
            )

    def test_violate_published(self):
        """违规下架已发布商品并保存原因（REQ-007）。"""
        seller = self.world.new_context()
        register(seller, "violate_seller", "13800043007")
        goods_id = publish_goods(seller, self.admin, title="违规商品")
        with self.assertRaises(ValidationError):
            self.admin.facade.violate(goods_id, " ")
        self.admin.facade.violate(goods_id, "涉嫌违禁品")
        detail = seller.facade.goods_detail(goods_id)
        self.assertEqual(detail["status"], GoodsStatus.VIOLATION_OFF.value)
        self.assertEqual(detail["violation_reason"], "涉嫌违禁品")

    def test_violate_reserved_voids_reservation(self):
        """违规下架已预约商品同时作废有效预约与候补（REQ-007、REQ-030）。"""
        seller = self.world.new_context()
        buyer1 = self.world.new_context()
        buyer2 = self.world.new_context()
        register(seller, "v2_seller", "13800043008")
        register(buyer1, "v2_buyer1", "13800043009")
        register(buyer2, "v2_buyer2", "13800043010")
        goods_id = publish_goods(seller, self.admin, title="违规预约商品")
        first = buyer1.facade.reserve(goods_id)
        second = buyer2.facade.reserve(goods_id)
        self.admin.facade.violate(goods_id, "违规")
        reservations1 = {r["id"]: r["status_label"]
                         for r in buyer1.facade.my_reservations()}
        reservations2 = {r["id"]: r["status_label"]
                         for r in buyer2.facade.my_reservations()}
        self.assertEqual(reservations1[first["reservation_id"]], "已作废")
        self.assertEqual(reservations2[second["reservation_id"]], "已作废")
        self.assertEqual(
            seller.facade.goods_detail(goods_id)["status"], GoodsStatus.VIOLATION_OFF.value
        )

    def test_adjust_category_published_back_to_pending(self):
        """管理员调整分类后商品回待审核（REQ-029）。"""
        seller = self.world.new_context()
        register(seller, "adj_seller", "13800043011")
        goods_id = publish_goods(seller, self.admin, title="调类商品")
        self.admin.facade.adjust_category(goods_id, 2)
        detail = seller.facade.goods_detail(goods_id)
        self.assertEqual(detail["status"], GoodsStatus.PENDING.value)
        self.assertEqual(detail["category_id"], 2)
        # 待审核期间卖家不能修改
        with self.assertRaises(IllegalTransitionError):
            seller.facade.modify_published(
                goods_id, detail["title"], detail["description"],
                detail["price_text"], 2,
            )

    def test_adjust_category_reserved_rejected(self):
        """已预约商品不能直接调整分类（REQ-029）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "adj_seller2", "13800043012")
        register(buyer, "adj_buyer", "13800043013")
        goods_id = publish_goods(seller, self.admin, title="已预约调类")
        buyer.facade.reserve(goods_id)
        with self.assertRaises(IllegalTransitionError):
            self.admin.facade.adjust_category(goods_id, 2)

    def test_category_management(self):
        """分类新增/改名/停用（REQ-028）。"""
        self.admin.facade.add_category("运动器材")
        categories = {c["name"]: c for c in self.admin.facade.list_categories()}
        self.assertIn("运动器材", categories)
        new_id = categories["运动器材"]["id"]
        self.admin.facade.rename_category(new_id, "运动健身")
        renamed = {c["name"]: c for c in self.admin.facade.list_categories()}
        self.assertIn("运动健身", renamed)
        # 停用后已发布商品仍正常展示与交易
        seller = self.world.new_context()
        register(seller, "cat_seller2", "13800043014")
        goods_id = publish_goods(
            seller, self.admin, title="停用分类下的商品", category_id=new_id
        )
        self.admin.facade.set_category_enabled(new_id, False)
        buyer = self.world.new_context()
        register(buyer, "cat_buyer", "13800043015")
        card = buyer.facade.goods_detail(goods_id)
        self.assertEqual(card["category_id"], new_id)
        self.assertEqual(card["status_label"], "已发布")
        # 重名分类拒绝
        with self.assertRaises(ConflictError):
            self.admin.facade.add_category("运动健身")


if __name__ == "__main__":
    unittest.main()
