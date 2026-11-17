# -*- coding: utf-8 -*-
"""操作日志单元测试：成功失败都记录、管理员查询（REQ-017）。"""

from __future__ import annotations

import unittest

from secondhand.domain.enums import LogAction
from secondhand.domain.errors import AuthError, PermissionDeniedError, ValidationError
from tests.helpers import SecondhandTestCase, publish_goods, register


class LogTest(SecondhandTestCase):
    """REQ-017：关键操作日志记录与查询。"""

    def test_success_log_recorded(self):
        """成功预约记一条成功日志。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "lg_seller", "13800091001")
        register(buyer, "lg_buyer", "13800091002")
        goods_id = publish_goods(seller, self.admin, title="日志商品")
        buyer.facade.reserve(goods_id)
        logs = self.admin.facade.query_logs(action=LogAction.RESERVE)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["result"], "成功")
        self.assertEqual(logs[0]["target_type"], "reservation")

    def test_failure_log_recorded(self):
        """失败操作也要记录，不能只记成功（REQ-017）。"""
        seller = self.world.new_context()
        register(seller, "fl_seller", "13800091003")
        goods = seller.facade.save_draft(
            title="失败日志商品", description="", price="1.00", category_id=1
        )
        with self.assertRaises(ValidationError):
            self.admin.facade.reject(goods["id"], "   ")  # 驳回没填原因 → 失败
        logs = self.admin.facade.query_logs(action=LogAction.REJECT)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["result"], "失败")
        self.assertIn("原因", logs[0]["fail_reason"])

    def test_login_failure_logged(self):
        """登录失败也记录（REQ-017）。"""
        ctx = self.world.new_context()
        register(ctx, "login_log_user", "13800091004")
        with self.assertRaises(AuthError):
            ctx.facade.login("login_log_user", "wrong-pass")
        logs = self.admin.facade.query_logs(action=LogAction.LOGIN_FAILED)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["result"], "失败")

    def test_query_by_operator(self):
        """按操作者查询（REQ-017）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "op_seller", "13800091005")
        buyer_user = register(buyer, "op_buyer", "13800091006")
        goods_id = publish_goods(seller, self.admin, title="操作者商品")
        buyer.facade.reserve(goods_id)
        logs = self.admin.facade.query_logs(
            action=LogAction.RESERVE, operator_id=buyer_user.id
        )
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["operator_id"], buyer_user.id)

    def test_normal_user_cannot_query_logs(self):
        """普通用户不能查询全站日志（REQ-002、REQ-017）。"""
        ctx = self.world.new_context()
        register(ctx, "log_peek", "13800091007")
        with self.assertRaises(PermissionDeniedError):
            ctx.facade.query_logs()


if __name__ == "__main__":
    unittest.main()
