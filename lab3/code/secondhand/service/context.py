# -*- coding: utf-8 -*-
"""应用上下文：依赖装配（对应实验二包图的 config 层职责）。

一个 AppContext = 一个数据库连接 + 全部仓储/服务 + 接口门面。
GUI 与 CLI 共用同一个 AppContext，多线程测试各自创建自己的上下文
（每个上下文持有独立连接，SQLite 靠文件锁保证并发安全）。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from secondhand.controller.facade import ApplicationFacade
from secondhand.repository.aux_repos import (
    IdempotencyRepository,
    LogRepository,
    ReviewRepository,
    SmsCodeRepository,
)
from secondhand.repository.category_repo import CategoryRepository
from secondhand.repository.database import Database
from secondhand.repository.goods_repo import GoodsImageRepository, GoodsRepository
from secondhand.repository.reservation_repo import ReservationRepository
from secondhand.repository.user_repo import UserRepository
from secondhand.service.auth_service import AuthService
from secondhand.service.category_service import CategoryService
from secondhand.service.contact_service import ContactService
from secondhand.service.goods_service import GoodsService
from secondhand.service.idempotency_service import IdempotencyService
from secondhand.service.log_service import LogService
from secondhand.service.reservation_service import ReservationService
from secondhand.service.review_service import ReviewService
from secondhand.service.search_service import SearchService
from secondhand.service.sms_service import ConsoleSmsSender, SmsSender, SmsService


class AppContext:
    """把数据库、仓储、服务装配在一起，并暴露统一接口门面。"""

    def __init__(
        self,
        db_path: str | Path,
        seed: bool = True,
        clock: Optional[Callable[[], datetime]] = None,
        sms_sender: Optional[SmsSender] = None,
    ):
        self._clock = clock or datetime.now
        self.db = Database(str(db_path))
        if seed:
            self.db.seed_defaults()

        self.user_repo = UserRepository(self.db)
        self.category_repo = CategoryRepository(self.db)
        self.goods_repo = GoodsRepository(self.db)
        self.image_repo = GoodsImageRepository(self.db)
        self.reservation_repo = ReservationRepository(self.db)
        self.review_repo = ReviewRepository(self.db)
        self.log_repo = LogRepository(self.db)
        self.sms_repo = SmsCodeRepository(self.db)
        self.idem_repo = IdempotencyRepository(self.db)

        self.log_service = LogService(self.log_repo, self._clock)
        self.sms_service = SmsService(
            self.sms_repo, sms_sender or ConsoleSmsSender(), self._clock
        )
        self.idempotency_service = IdempotencyService(self.idem_repo, self._clock)
        self.auth_service = AuthService(
            self.user_repo,
            self.reservation_repo,
            self.goods_repo,
            self.sms_service,
            self.log_service,
            self._clock,
        )
        self.category_service = CategoryService(self.category_repo)
        self.goods_service = GoodsService(
            self.db,
            self.goods_repo,
            self.image_repo,
            self.category_repo,
            self.reservation_repo,
            self.log_service,
            self._clock,
        )
        self.reservation_service = ReservationService(
            self.db,
            self.goods_repo,
            self.reservation_repo,
            self.user_repo,
            self.idempotency_service,
            self.log_service,
            self._clock,
        )
        self.contact_service = ContactService(
            self.reservation_repo, self.goods_repo, self.user_repo
        )
        self.review_service = ReviewService(
            self.db,
            self.review_repo,
            self.reservation_repo,
            self.goods_repo,
            self.log_service,
            self._clock,
        )
        self.search_service = SearchService(
            self.goods_repo,
            self.category_repo,
            self.reservation_repo,
            self.user_repo,
            self._clock,
        )
        self.facade = ApplicationFacade(self)

    def now(self) -> datetime:
        """当前时间（可注入时钟，便于测试）。"""
        return self._clock()

    def close(self) -> None:
        """关闭数据库连接。"""
        self.db.close()
