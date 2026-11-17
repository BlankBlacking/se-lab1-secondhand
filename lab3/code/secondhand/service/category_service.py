# -*- coding: utf-8 -*-
"""分类服务：管理员新增/改名/停用，只停用不删除（REQ-028）。"""

from __future__ import annotations

import sqlite3
from typing import Optional

from secondhand.domain.entities import Category
from secondhand.domain.errors import ConflictError, NotFoundError, ValidationError
from secondhand.repository.category_repo import CategoryRepository


class CategoryService:
    """分类模块的业务规则。"""

    def __init__(self, category_repo: CategoryRepository):
        self._categories = category_repo

    def add(self, name: str) -> Category:
        """新增分类（管理员）。"""
        name = (name or "").strip()
        if not name:
            raise ValidationError("分类名不能为空")
        try:
            category_id = self._categories.create(name)
        except sqlite3.IntegrityError:
            raise ConflictError("分类名已存在") from None
        category = self._categories.get(category_id)
        if category is None:
            raise NotFoundError("分类创建失败")
        return category

    def rename(self, category_id: int, name: str) -> None:
        """改名；已发布商品的分类名随之更新（REQ-028）。"""
        name = (name or "").strip()
        if not name:
            raise ValidationError("分类名不能为空")
        self._require(category_id)
        try:
            self._categories.rename(category_id, name)
        except sqlite3.IntegrityError:
            raise ConflictError("分类名已存在") from None

    def set_enabled(self, category_id: int, enabled: bool) -> None:
        """启停用；停用不影响已发布商品（REQ-028）。"""
        self._require(category_id)
        self._categories.set_enabled(category_id, enabled)

    def list(self, enabled_only: bool = False) -> list[Category]:
        """列出分类。"""
        return self._categories.list_all(enabled_only=enabled_only)

    def get(self, category_id: int) -> Optional[Category]:
        """按主键查询。"""
        return self._categories.get(category_id)

    def _require(self, category_id: int) -> Category:
        category = self._categories.get(category_id)
        if category is None:
            raise NotFoundError("分类不存在")
        return category
