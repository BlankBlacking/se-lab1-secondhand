# -*- coding: utf-8 -*-
"""测试公共设施：临时数据库、可拨动时钟、多角色上下文。

每个测试用例通过 :class:`World` 拿到共享同一数据库文件的多个角色上下文
（每个上下文持有独立 SQLite 连接与独立会话，模拟真实多客户端）。
"""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta
from typing import Optional

from secondhand.domain.enums import CodePurpose
from secondhand.service.context import AppContext

_START = datetime(2026, 11, 17, 12, 0, 0)


class FakeClock:
    """可拨动的时钟：测试锁定/有效期等时间相关规则。"""

    def __init__(self, start: Optional[datetime] = None):
        self.now = start or _START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        """向前拨动时间，例如 advance(minutes=10)。"""
        self.now = self.now + timedelta(**kwargs)


class World:
    """共享同一测试库的多角色上下文容器。"""

    def __init__(self, clock: Optional[FakeClock] = None):
        self.tmp = tempfile.TemporaryDirectory(prefix="secondhand_test_")
        self.db_path = os.path.join(self.tmp.name, "test.db")
        self.clock = clock or FakeClock()
        self._contexts: list[AppContext] = []
        self.admin = self.new_context(seed=True)
        self.admin.facade.login("admin", "admin123456")

    def new_context(self, seed: bool = False) -> AppContext:
        """再开一个角色上下文（独立连接、独立会话）。"""
        ctx = AppContext(self.db_path, seed=seed, clock=self.clock)
        self._contexts.append(ctx)
        return ctx

    def close(self) -> None:
        """关闭全部上下文并清理临时目录。"""
        for ctx in self._contexts:
            ctx.close()
        self.tmp.cleanup()


class SecondhandTestCase(unittest.TestCase):
    """基础测试类：自动创建/销毁 World。"""

    def setUp(self) -> None:
        self.world = World()
        self.admin = self.world.admin

    def tearDown(self) -> None:
        self.world.close()


def register(
    ctx: AppContext,
    username: str,
    phone: str,
    password: str = "pass123456",
):
    """Mock 短信注册并自动登录，返回用户对象。"""
    code = ctx.facade.send_code(phone, CodePurpose.REGISTER)
    return ctx.facade.register(username, password, phone, code)


def publish_goods(
    seller: AppContext,
    admin: AppContext,
    title: str = "测试商品",
    price: str = "10.00",
    category_id: int = 1,
    description: str = "测试描述",
) -> int:
    """发布一件商品：草稿 → 提交 → 审核通过，返回商品编号。"""
    goods = seller.facade.save_draft(
        title=title, description=description, price=price, category_id=category_id
    )
    seller.facade.submit_for_review(goods["id"])
    admin.facade.approve(goods["id"])
    return goods["id"]
