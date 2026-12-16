# -*- coding: utf-8 -*-
"""评价服务：交易完成后双方互评、综合评分聚合（REQ-025、REQ-026）。

评价关联**交易（预约）**而非商品；同一方对同一笔交易最多评价一次（唯一
约束兜底）；综合评分 = 收到的全部有效评价分数的算术平均，保留一位小数，
从未收到评价的用户显示“无”（返回 None，不显示 0 分）。
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from secondhand.domain.enums import LogAction, ReservationStatus
from secondhand.domain.errors import (
    ConflictError,
    DomainError,
    IllegalTransitionError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from secondhand.repository.aux_repos import ReviewRepository
from secondhand.repository.database import Database
from secondhand.repository.goods_repo import GoodsRepository
from secondhand.repository.reservation_repo import ReservationRepository
from secondhand.service.log_service import LogService


class ReviewService:
    """交易与评价模块的业务规则。"""

    def __init__(
        self,
        db: Database,
        review_repo: ReviewRepository,
        reservation_repo: ReservationRepository,
        goods_repo: GoodsRepository,
        log_service: LogService,
        clock,
    ):
        self._db = db
        self._reviews = review_repo
        self._reservations = reservation_repo
        self._goods = goods_repo
        self._log = log_service
        self._clock = clock

    def review(
        self, reviewer_id: int, reservation_id: int, score: int, comment: str = ""
    ) -> None:
        """对一笔已完成交易中的对方进行评价（REQ-025）。"""
        # 布尔值是 int 的子类，5.0 也与 5 相等；不能只判断成员关系。
        if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
            raise ValidationError("评分必须是 1～5 的整数")
        comment = (comment or "").strip()
        try:
            with self._db.immediate():
                reservation = self._reservations.get(reservation_id)
                if reservation is None:
                    raise NotFoundError("交易不存在")
                if reservation.status is not ReservationStatus.COMPLETED:
                    raise IllegalTransitionError("交易未完成，不能评价")
                goods = self._goods.get(reservation.goods_id)
                if goods is None:
                    raise NotFoundError("商品不存在")
                if reviewer_id == reservation.buyer_id:
                    reviewee_id = goods.seller_id
                elif reviewer_id == goods.seller_id:
                    reviewee_id = reservation.buyer_id
                else:
                    raise PermissionDeniedError("非该交易双方，不能评价")
                if self._reviews.exists(reservation_id, reviewer_id):
                    raise ConflictError("您已对该交易评价过，不能重复评价")
                try:
                    self._reviews.create(
                        reservation_id, reviewer_id, reviewee_id,
                        score, comment, self._clock(),
                    )
                except sqlite3.IntegrityError:
                    raise ConflictError("您已对该交易评价过，不能重复评价") from None
                self._log.record(
                    LogAction.REVIEW, reviewer_id, "reservation", reservation_id
                )
        except DomainError as exc:
            self._log.record_failure(
                LogAction.REVIEW, reviewer_id, "reservation", reservation_id, exc
            )
            raise

    def credit(self, user_id: int) -> Optional[float]:
        """综合评分：无评价返回 None（界面显示“无”），否则保留一位小数（REQ-026）。"""
        scores = self._reviews.scores_received(user_id)
        if not scores:
            return None
        return round(sum(scores) / len(scores), 1)

    def credit_text(self, user_id: int) -> str:
        """综合评分展示文本：无评价显示“无”，有评价保留一位小数。"""
        value = self.credit(user_id)
        return "无" if value is None else f"{value:.1f}"
