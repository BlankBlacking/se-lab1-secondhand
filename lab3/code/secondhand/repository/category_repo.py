# -*- coding: utf-8 -*-
"""分类仓储：只停用不删除（REQ-028）。"""

from __future__ import annotations

import sqlite3
from typing import Optional

from secondhand.domain.entities import Category
from secondhand.repository.database import Database


def _row_to_category(row: sqlite3.Row) -> Category:
    return Category(
        id=row["id"],
        name=row["name"],
        enabled=bool(row["enabled"]),
        sort_no=row["sort_no"],
    )


class CategoryRepository:
    """category 表数据访问。"""

    def __init__(self, db: Database):
        self._db = db

    def create(self, name: str, sort_no: int = 0) -> int:
        """新增分类；重名抛 IntegrityError。"""
        cursor = self._db.execute(
            "INSERT INTO category (name, enabled, sort_no) VALUES (?, 1, ?)",
            (name, sort_no),
        )
        return int(cursor.lastrowid)

    def get(self, category_id: int) -> Optional[Category]:
        """按主键查询。"""
        row = self._db.query_one("SELECT * FROM category WHERE id = ?", (category_id,))
        return _row_to_category(row) if row else None

    def list_all(self, enabled_only: bool = False) -> list[Category]:
        """列出分类，可按启用状态过滤。"""
        sql = "SELECT * FROM category"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY sort_no, id"
        return [_row_to_category(row) for row in self._db.query_all(sql)]

    def rename(self, category_id: int, name: str) -> None:
        """改名（REQ-028）。"""
        self._db.execute("UPDATE category SET name = ? WHERE id = ?", (name, category_id))

    def set_enabled(self, category_id: int, enabled: bool) -> None:
        """启停用；停用不影响已发布商品（REQ-028）。"""
        self._db.execute(
            "UPDATE category SET enabled = ? WHERE id = ?", (int(enabled), category_id)
        )
