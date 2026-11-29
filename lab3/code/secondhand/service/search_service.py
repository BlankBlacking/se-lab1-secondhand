# -*- coding: utf-8 -*-
"""查询与统计服务：组合查询（REQ-008）与分类统计（REQ-016）。

可见范围按角色裁剪（REQ-002）：访客和买家默认查已发布商品；登录买家
可查询已预约商品以加入候补。其他非公开状态仅卖家本人和管理员可查。已注销卖家的
商品对外一律不可见（REQ-033）。
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Optional

from secondhand.domain.entities import Goods, GoodsQuery, User
from secondhand.domain.enums import GoodsStatus
from secondhand.domain.errors import NotFoundError, PermissionDeniedError, ValidationError
from secondhand.repository.category_repo import CategoryRepository
from secondhand.repository.goods_repo import GoodsRepository
from secondhand.repository.reservation_repo import ReservationRepository
from secondhand.repository.user_repo import UserRepository


class SearchService:
    """查询与统计模块的业务规则。"""

    def __init__(
        self,
        goods_repo: GoodsRepository,
        category_repo: CategoryRepository,
        reservation_repo: ReservationRepository,
        user_repo: UserRepository,
        clock,
    ):
        self._goods = goods_repo
        self._categories = category_repo
        self._reservations = reservation_repo
        self._users = user_repo
        self._clock = clock

    def query(self, viewer: Optional[User], query: GoodsQuery) -> list[Goods]:
        """按角色裁剪可见范围后执行组合查询（REQ-008）。"""
        if query.price_min_cents is not None and query.price_max_cents is not None:
            if query.price_min_cents > query.price_max_cents:
                raise ValidationError("价格下限不能大于上限")
        status = query.status
        if status in (None, GoodsStatus.PUBLISHED):
            return self._goods.search(replace(query, status=GoodsStatus.PUBLISHED))
        if viewer is None:
            raise PermissionDeniedError("请先登录")
        if viewer.is_admin or status is GoodsStatus.RESERVED:
            return self._goods.search(query)
        return self._goods.search(replace(query, seller_id=viewer.id))

    def detail(self, viewer: Optional[User], goods_id: int) -> Goods:
        """商品详情：按权限裁剪（REQ-002、REQ-033）。

        可见条件：查看者是管理员；或查看者就是卖家本人；否则卖家必须未
        注销，且商品已发布、已预约且查看者登录、或查看者有历史预约记录。
        """
        goods = self._goods.get(goods_id)
        if goods is None:
            raise NotFoundError("商品不存在")
        seller = self._users.get(goods.seller_id)
        if viewer is not None and viewer.is_admin:
            return goods
        if viewer is not None and goods.seller_id == viewer.id:
            return goods
        if seller is None or seller.is_cancelled:
            raise NotFoundError("商品不存在")
        if viewer is not None and any(
            reservation.buyer_id == viewer.id
            for reservation in self._reservations.list_by_goods(goods_id)
        ):
            return goods
        if goods.status is GoodsStatus.PUBLISHED:
            return goods
        if viewer is not None and goods.status is GoodsStatus.RESERVED:
            return goods
        raise NotFoundError("商品不存在")

    def category_stats(self) -> list[dict]:
        """每个分类的已发布数量与近 30 天完成数量，空分类也列出（REQ-016）。"""
        since = self._clock() - timedelta(days=30)
        rows = []
        for category in self._categories.list_all():
            rows.append(
                {
                    "category_id": category.id,
                    "category": category.name,
                    "enabled": category.enabled,
                    "published": self._goods.count_by_category_and_status(
                        category.id, GoodsStatus.PUBLISHED
                    ),
                    "completed_30d": self._goods.count_completed_since(category.id, since),
                }
            )
        return rows
