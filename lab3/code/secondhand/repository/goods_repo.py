# -*- coding: utf-8 -*-
"""商品与商品图片仓储。

商品状态、价格（分为单位整数）的读写都在此层；图片规则（数量/大小/格式）
在服务层校验后由 :class:`GoodsImageRepository` 落库（REQ-027）。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Iterable, Optional

from secondhand.domain.entities import Goods, GoodsImage, GoodsQuery
from secondhand.domain.enums import GoodsStatus
from secondhand.repository.database import Database
from secondhand.repository.timeutil import iso, parse_iso

_GOODS_COLUMNS = (
    "id, seller_id, category_id, title, description, price_cents, status,"
    " reject_reason, violation_reason, published_at, completed_at, created_at, updated_at"
)


def _row_to_goods(row: sqlite3.Row) -> Goods:
    return Goods(
        id=row["id"],
        seller_id=row["seller_id"],
        category_id=row["category_id"],
        title=row["title"],
        description=row["description"],
        price_cents=row["price_cents"],
        status=GoodsStatus(row["status"]),
        reject_reason=row["reject_reason"],
        violation_reason=row["violation_reason"],
        published_at=parse_iso(row["published_at"]),
        completed_at=parse_iso(row["completed_at"]),
        created_at=parse_iso(row["created_at"]),
        updated_at=parse_iso(row["updated_at"]),
    )


def _row_to_image(row: sqlite3.Row) -> GoodsImage:
    return GoodsImage(
        id=row["id"],
        goods_id=row["goods_id"],
        url=row["url"],
        size_bytes=row["size_bytes"],
        content_type=row["content_type"],
        sort_no=row["sort_no"],
    )


class GoodsRepository:
    """goods 表数据访问。"""

    def __init__(self, db: Database):
        self._db = db

    def create(
        self,
        seller_id: int,
        category_id: int,
        title: str,
        description: str,
        price_cents: int,
        now: datetime,
    ) -> int:
        """新建草稿商品，返回商品编号。"""
        cursor = self._db.execute(
            "INSERT INTO goods (seller_id, category_id, title, description, price_cents,"
            " status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (seller_id, category_id, title, description, price_cents,
             GoodsStatus.DRAFT.value, iso(now), iso(now)),
        )
        return int(cursor.lastrowid)

    def get(self, goods_id: int) -> Optional[Goods]:
        """按主键查询。"""
        row = self._db.query_one(
            f"SELECT {_GOODS_COLUMNS} FROM goods WHERE id = ?", (goods_id,)
        )
        return _row_to_goods(row) if row else None

    def list_by_seller(self, seller_id: int) -> list[Goods]:
        """卖家名下全部状态商品（REQ-008）。"""
        rows = self._db.query_all(
            f"SELECT {_GOODS_COLUMNS} FROM goods WHERE seller_id = ?"
            " ORDER BY updated_at DESC, id DESC",
            (seller_id,),
        )
        return [_row_to_goods(row) for row in rows]

    def update_status(self, goods_id: int, status: GoodsStatus, now: datetime) -> None:
        """更新状态（调用方保证状态机已校验）。"""
        self._db.execute(
            "UPDATE goods SET status = ?, updated_at = ? WHERE id = ?",
            (status.value, iso(now), goods_id),
        )

    def update_content(
        self,
        goods_id: int,
        title: str,
        description: str,
        price_cents: int,
        category_id: int,
        now: datetime,
    ) -> None:
        """更新内容字段（草稿编辑；已发布修改由服务层先改状态）。"""
        self._db.execute(
            "UPDATE goods SET title = ?, description = ?, price_cents = ?,"
            " category_id = ?, updated_at = ? WHERE id = ?",
            (title, description, price_cents, category_id, iso(now), goods_id),
        )

    def update_category(self, goods_id: int, category_id: int, now: datetime) -> None:
        """管理员调整分类（REQ-029）。"""
        self._db.execute(
            "UPDATE goods SET category_id = ?, updated_at = ? WHERE id = ?",
            (category_id, iso(now), goods_id),
        )

    def set_reject_reason(self, goods_id: int, reason: str) -> None:
        """驳回时保存原因（REQ-004）。"""
        self._db.execute(
            "UPDATE goods SET reject_reason = ? WHERE id = ?", (reason, goods_id)
        )

    def clear_reject_reason(self, goods_id: int) -> None:
        """重新提交时清除上次驳回原因。"""
        self._db.execute("UPDATE goods SET reject_reason = NULL WHERE id = ?", (goods_id,))

    def set_violation_reason(self, goods_id: int, reason: str) -> None:
        """违规下架保存原因（REQ-007）。"""
        self._db.execute(
            "UPDATE goods SET violation_reason = ? WHERE id = ?", (reason, goods_id)
        )

    def mark_published(self, goods_id: int, now: datetime) -> None:
        """审核通过时记录发布时间（REQ-004）。"""
        self._db.execute(
            "UPDATE goods SET published_at = ?, updated_at = ? WHERE id = ?",
            (iso(now), iso(now), goods_id),
        )

    def mark_completed(self, goods_id: int, now: datetime) -> None:
        """交易完成时记录完成时间（REQ-011）。"""
        self._db.execute(
            "UPDATE goods SET completed_at = ?, updated_at = ? WHERE id = ?",
            (iso(now), iso(now), goods_id),
        )

    def search(self, query: GoodsQuery) -> list[Goods]:
        """组合条件查询（REQ-008）：调用方负责按角色约束可见状态范围。

        返回的商品按更新时间倒序；已注销卖家的商品在 SQL 中直接排除（REQ-033）。
        """
        columns = ", ".join(f"g.{column}" for column in _GOODS_COLUMNS.split(", "))
        sql = (
            f"SELECT {columns} FROM goods g"
            " JOIN user u ON u.id = g.seller_id"
            " WHERE u.status = 'active'"
        )
        params: list = []
        if query.status is not None:
            sql += " AND g.status = ?"
            params.append(query.status.value)
        if query.keyword:
            sql += " AND g.title LIKE ?"
            params.append(f"%{query.keyword}%")
        if query.category_id is not None:
            sql += " AND g.category_id = ?"
            params.append(query.category_id)
        if query.price_min_cents is not None:
            sql += " AND g.price_cents >= ?"
            params.append(query.price_min_cents)
        if query.price_max_cents is not None:
            sql += " AND g.price_cents <= ?"
            params.append(query.price_max_cents)
        if query.seller_id is not None:
            sql += " AND g.seller_id = ?"
            params.append(query.seller_id)
        sql += " ORDER BY g.updated_at DESC, g.id DESC"
        return [_row_to_goods(row) for row in self._db.query_all(sql, tuple(params))]

    def count_by_category_and_status(self, category_id: int, status: GoodsStatus) -> int:
        """按分类统计指定状态数量（REQ-016）。"""
        row = self._db.query_one(
            "SELECT COUNT(*) AS n FROM goods WHERE category_id = ? AND status = ?",
            (category_id, status.value),
        )
        return int(row["n"]) if row else 0

    def count_completed_since(self, category_id: int, since: datetime) -> int:
        """按分类统计近 30 天进入交易完成的商品数（REQ-016）。"""
        row = self._db.query_one(
            "SELECT COUNT(*) AS n FROM goods WHERE category_id = ? AND status = ?"
            " AND completed_at >= ?",
            (category_id, GoodsStatus.COMPLETED.value, iso(since)),
        )
        return int(row["n"]) if row else 0

    def has_active_reservation_for_seller(self, seller_id: int) -> bool:
        """卖家名下是否存在带有效预约的商品（注销前置检查，REQ-033）。"""
        row = self._db.query_one(
            "SELECT 1 FROM goods g JOIN reservation r ON r.goods_id = g.id"
            " WHERE g.seller_id = ? AND r.status IN ('waiting_confirm', 'confirmed')"
            " LIMIT 1",
            (seller_id,),
        )
        return row is not None


class GoodsImageRepository:
    """goods_image 表数据访问（REQ-027）。"""

    def __init__(self, db: Database):
        self._db = db

    def count(self, goods_id: int) -> int:
        """当前图片数量。"""
        row = self._db.query_one(
            "SELECT COUNT(*) AS n FROM goods_image WHERE goods_id = ?", (goods_id,)
        )
        return int(row["n"]) if row else 0

    def add(
        self, goods_id: int, url: str, size_bytes: int, content_type: str, sort_no: int
    ) -> None:
        """追加一张图片元数据。"""
        self._db.execute(
            "INSERT INTO goods_image (goods_id, url, size_bytes, content_type, sort_no)"
            " VALUES (?, ?, ?, ?, ?)",
            (goods_id, url, size_bytes, content_type, sort_no),
        )

    def delete_all(self, goods_id: int) -> None:
        """删除商品全部图片（编辑时整体替换）。"""
        self._db.execute("DELETE FROM goods_image WHERE goods_id = ?", (goods_id,))

    def list_by_goods(self, goods_id: int) -> list[GoodsImage]:
        """按顺序列出商品图片。"""
        rows = self._db.query_all(
            "SELECT * FROM goods_image WHERE goods_id = ? ORDER BY sort_no, id",
            (goods_id,),
        )
        return [_row_to_image(row) for row in rows]

    def save_all(self, goods_id: int, urls: Iterable[tuple[str, int, str]]) -> None:
        """整体替换图片集合：先删后插，顺序即 sort_no。"""
        self.delete_all(goods_id)
        for sort_no, (url, size_bytes, content_type) in enumerate(urls, start=1):
            self.add(goods_id, url, size_bytes, content_type, sort_no)
