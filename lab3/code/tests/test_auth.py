# -*- coding: utf-8 -*-
"""账号模块单元测试：注册、登录、锁定、改手机号、注销（REQ-001、019、031～033）。"""

from __future__ import annotations

import unittest

from secondhand.domain.enums import CodePurpose
from secondhand.domain.errors import (
    AuthError,
    ConflictError,
    PermissionDeniedError,
    ValidationError,
)
from secondhand.service.context import AppContext
from tests.helpers import FakeClock, SecondhandTestCase, World, publish_goods, register


class RegisterTest(SecondhandTestCase):
    """REQ-001、REQ-031：注册与手机号验证。"""

    def test_register_success_and_login(self):
        """正常注册后可以登录，且注册即登录。"""
        ctx = self.world.new_context()
        user = register(ctx, "alice", "13800001111")
        self.assertIsNotNone(user.id)
        self.assertIsNotNone(ctx.facade.current_user)
        other = self.world.new_context()
        other.facade.login("alice", "pass123456")
        self.assertEqual(other.facade.current_user.id, user.id)

    def test_duplicate_username_rejected(self):
        """重复用户名拒绝注册（REQ-001 异常口径）。"""
        ctx = self.world.new_context()
        register(ctx, "bob", "13800002222")
        with self.assertRaises(ConflictError):
            register(self.world.new_context(), "bob", "13800003333")

    def test_duplicate_phone_rejected(self):
        """同一手机号不能注册两个账号（REQ-031）。"""
        ctx = self.world.new_context()
        register(ctx, "carol", "13800004444")
        with self.assertRaises(ConflictError):
            register(self.world.new_context(), "dave", "13800004444")

    def test_wrong_code_rejected(self):
        """验证码错误时拒绝注册。"""
        ctx = self.world.new_context()
        ctx.facade.send_code("13800005555", CodePurpose.REGISTER)
        with self.assertRaises(AuthError):
            ctx.facade.register("eve", "pass123456", "13800005555", "000000")

    def test_expired_code_rejected(self):
        """验证码过期时拒绝注册（REQ-031）。"""
        clock = FakeClock()
        world = World(clock=clock)
        try:
            ctx = world.new_context()
            ctx.facade.send_code("13800006666", CodePurpose.REGISTER)
            clock.advance(minutes=6)
            with self.assertRaises(AuthError):
                ctx.facade.register("frank", "pass123456", "13800006666", "123456")
        finally:
            world.close()

    def test_invalid_phone_rejected(self):
        """手机号格式不合法时拒绝提交（REQ-031）。"""
        ctx = self.world.new_context()
        with self.assertRaises(ValidationError):
            ctx.facade.send_code("12345", CodePurpose.REGISTER)

    def test_short_password_rejected(self):
        """密码过短拒绝注册。"""
        ctx = self.world.new_context()
        code = ctx.facade.send_code("13800007777", CodePurpose.REGISTER)
        with self.assertRaises(ValidationError):
            ctx.facade.register("grace", "123", "13800007777", code)


class LoginTest(SecondhandTestCase):
    """REQ-019：密码摘要保存与连续失败锁定。"""

    def test_password_stored_hashed(self):
        """数据库中保存的是单向摘要，不是明文。"""
        ctx = self.world.new_context()
        register(ctx, "hash_user", "13800008888", password="secret123")
        row = ctx.db.query_one("SELECT password_hash, salt FROM user WHERE username = ?",
                               ("hash_user",))
        self.assertNotEqual(row["password_hash"], "secret123")
        self.assertNotIn("secret123", row["password_hash"])

    def test_wrong_password_login_failed(self):
        """密码错误登录失败。"""
        ctx = self.world.new_context()
        register(ctx, "lock_user", "13800009999")
        with self.assertRaises(AuthError):
            ctx.facade.login("lock_user", "wrong-pass")

    def test_five_failures_lock_ten_minutes(self):
        """连续 5 次错误锁定 10 分钟，锁定期内正确密码也拒绝（REQ-019）。"""
        clock = FakeClock()
        world = World(clock=clock)
        try:
            ctx = world.new_context()
            register(ctx, "lock_user", "13800010000")
            for _ in range(5):
                with self.assertRaises(AuthError):
                    ctx.facade.login("lock_user", "wrong-pass")
            with self.assertRaises(AuthError) as caught:
                ctx.facade.login("lock_user", "pass123456")
            self.assertIn("锁定", str(caught.exception))
            clock.advance(minutes=10)
            user = ctx.facade.login("lock_user", "pass123456")
            self.assertEqual(user.username, "lock_user")
        finally:
            world.close()

    def test_success_resets_fail_count(self):
        """成功登录后连续失败次数清零：失败 4 次 → 成功 → 再失败 5 次才锁定。"""
        clock = FakeClock()
        world = World(clock=clock)
        try:
            ctx = world.new_context()
            register(ctx, "reset_user", "13800010001")
            for _ in range(4):
                with self.assertRaises(AuthError):
                    ctx.facade.login("reset_user", "wrong-pass")
            ctx.facade.login("reset_user", "pass123456")  # 成功清零
            for _ in range(5):
                with self.assertRaises(AuthError):
                    ctx.facade.login("reset_user", "wrong-pass")
            with self.assertRaises(AuthError) as caught:
                ctx.facade.login("reset_user", "pass123456")
            self.assertIn("锁定", str(caught.exception))
        finally:
            world.close()

    def test_cancelled_account_cannot_login(self):
        """已注销账号不能登录（REQ-033）。"""
        ctx = self.world.new_context()
        register(ctx, "gone_user", "13800010002")
        ctx.facade.cancel_account()
        with self.assertRaises(AuthError):
            ctx.facade.login("gone_user", "pass123456")


class ChangePhoneTest(SecondhandTestCase):
    """REQ-032：修改注册手机号需旧号、新号双重验证。"""

    def test_change_phone_success(self):
        """双重验证通过后换号，旧号可被重新注册。"""
        ctx = self.world.new_context()
        register(ctx, "phone_user", "13800020001")
        old_code = ctx.facade.send_code("13800020001", CodePurpose.CHANGE_PHONE_OLD)
        new_code = ctx.facade.send_code("13800020002", CodePurpose.CHANGE_PHONE_NEW)
        ctx.facade.change_phone("13800020002", old_code, new_code)
        other = self.world.new_context()
        code = other.facade.send_code("13800020001", CodePurpose.REGISTER)
        user = other.facade.register("reborn", "pass123456", "13800020001", code)
        self.assertIsNotNone(user.id)

    def test_wrong_old_code_keeps_phone(self):
        """旧号验证码错误时修改失败，原手机号不变。"""
        ctx = self.world.new_context()
        register(ctx, "phone_user2", "13800020003")
        new_code = ctx.facade.send_code("13800020004", CodePurpose.CHANGE_PHONE_NEW)
        with self.assertRaises(AuthError):
            ctx.facade.change_phone("13800020004", "000000", new_code)
        user = ctx.auth_service.get_user(ctx.facade.current_user.id)
        self.assertEqual(user.phone, "13800020003")

    def test_taken_new_phone_rejected(self):
        """新号码已被占用时拒绝。"""
        ctx = self.world.new_context()
        register(ctx, "phone_user3", "13800020005")
        register(self.world.new_context(), "other_user", "13800020006")
        old_code = ctx.facade.send_code("13800020005", CodePurpose.CHANGE_PHONE_OLD)
        new_code = ctx.facade.send_code("13800020006", CodePurpose.CHANGE_PHONE_NEW)
        with self.assertRaises(ConflictError):
            ctx.facade.change_phone("13800020006", old_code, new_code)


class CancelAccountTest(SecondhandTestCase):
    """REQ-033：注销与数据可见性。"""

    def test_cancel_account_hides_goods(self):
        """注销后卖家商品对外不可见，历史记录保留（REQ-002、REQ-033）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        seller_user = register(seller, "sell_all", "13800030001")
        register(buyer, "buy_one", "13800030002")
        goods_id = publish_goods(seller, self.admin, title="注销测试商品")
        result = buyer.facade.reserve(goods_id)
        seller.facade.confirm_reservation(result["reservation_id"])
        buyer.facade.complete_reservation(result["reservation_id"])
        buyer.facade.review(result["reservation_id"], 5)
        seller.facade.cancel_account()
        # 商品对买家不可见：已注销卖家的商品显示为不存在
        with self.assertRaises(Exception) as caught:
            buyer.facade.goods_detail(goods_id)
        self.assertIn("不存在", str(caught.exception))
        # 主页显示已注销
        card = self.admin.facade.user_card(seller_user.id)
        self.assertEqual(card["status_label"], "已注销")
        self.assertFalse(card["exists"])
        # 历史交易评价仍保留
        self.assertEqual(buyer.facade.my_reservations()[0]["status_label"], "已完成")
        # 原手机号可重新注册
        other = self.world.new_context()
        code = other.facade.send_code("13800030001", CodePurpose.REGISTER)
        reborn = other.facade.register("new_life", "pass123456", "13800030001", code)
        self.assertIsNotNone(reborn.id)

    def test_cancel_with_active_reservation_rejected(self):
        """存在未完成预约时按拒绝注销处理（REQ-033 假设口径）。"""
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "busy_seller", "13800030003")
        register(buyer, "busy_buyer", "13800030004")
        goods_id = publish_goods(seller, self.admin, title="忙线商品")
        buyer.facade.reserve(goods_id)
        with self.assertRaises(ConflictError):
            seller.facade.cancel_account()
        with self.assertRaises(ConflictError):
            buyer.facade.cancel_account()

    def test_admin_cannot_be_cancelled_through_register(self):
        """管理员账号不能通过注册页面获得（REQ-001）。"""
        ctx = self.world.new_context()
        with self.assertRaises(ConflictError):
            register(ctx, "admin", "13800030005")

    def test_cannot_use_admin_ops_as_user(self):
        """普通用户不能执行管理员操作（REQ-002）。"""
        ctx = self.world.new_context()
        register(ctx, "normal_user", "13800030006")
        with self.assertRaises(PermissionDeniedError):
            ctx.facade.approve(1)
        with self.assertRaises(PermissionDeniedError):
            ctx.facade.stats()


if __name__ == "__main__":
    unittest.main()
