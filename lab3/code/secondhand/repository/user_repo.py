# -*- coding: utf-8 -*-
"""用户仓储：账号的唯一约束（用户名/手机号）在此层落到数据库（REQ-015）。"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Optional

from secondhand.domain.entities import User
from secondhand.domain.enums import Role, UserStatus
from secondhand.repository.database import Database
from secondhand.repository.timeutil import iso, parse_iso

_USER_COLUMNS = (
    "id, username, password_hash, salt, phone, role, status,"
    " fail_count, lock_until, cancelled_at, created_at"
)


def _row_to_user(row: sqlite3.Row) -> User:
    return User(
        id=row["id"],
        username=row["username"],
        password_hash=row["password_hash"],
        salt=row["salt"],
        phone=row["phone"],
        role=Role(row["role"]),
        status=UserStatus(row["status"]),
        fail_count=row["fail_count"],
        lock_until=parse_iso(row["lock_until"]),
        cancelled_at=parse_iso(row["cancelled_at"]),
        created_at=parse_iso(row["created_at"]),
    )


class UserRepository:
    """user 表数据访问。"""

    def __init__(self, db: Database):
        self._db = db

    def create(
        self, username: str, password_hash: str, salt: str, phone: str, now: datetime
    ) -> int:
        """插入用户；用户名或手机号重复抛 sqlite3.IntegrityError，由服务层翻译。"""
        cursor = self._db.execute(
            "INSERT INTO user (username, password_hash, salt, phone, role, status,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (username, password_hash, salt, phone, Role.USER.value,
             UserStatus.ACTIVE.value, iso(now)),
        )
        return int(cursor.lastrowid)

    def get(self, user_id: int) -> Optional[User]:
        """按主键查询。"""
        row = self._db.query_one(f"SELECT {_USER_COLUMNS} FROM user WHERE id = ?", (user_id,))
        return _row_to_user(row) if row else None

    def get_by_username(self, username: str) -> Optional[User]:
        """按用户名查询（唯一）。"""
        row = self._db.query_one(
            f"SELECT {_USER_COLUMNS} FROM user WHERE username = ?", (username,)
        )
        return _row_to_user(row) if row else None

    def get_by_phone(self, phone: str) -> Optional[User]:
        """按手机号查询（唯一，注销后置 NULL 释放）。"""
        row = self._db.query_one(
            f"SELECT {_USER_COLUMNS} FROM user WHERE phone = ?", (phone,)
        )
        return _row_to_user(row) if row else None

    def update_phone(self, user_id: int, phone: str) -> None:
        """更新注册手机号（REQ-032）。"""
        self._db.execute("UPDATE user SET phone = ? WHERE id = ?", (phone, user_id))

    def update_credentials(self, user_id: int, password_hash: str, salt: str) -> None:
        """更新密码摘要。"""
        self._db.execute(
            "UPDATE user SET password_hash = ?, salt = ? WHERE id = ?",
            (password_hash, salt, user_id),
        )

    def update_fail(self, user_id: int, fail_count: int, lock_until: Optional[datetime]) -> None:
        """记录一次登录失败，必要时写入锁定期（REQ-019）。"""
        self._db.execute(
            "UPDATE user SET fail_count = ?, lock_until = ? WHERE id = ?",
            (fail_count, iso(lock_until), user_id),
        )

    def reset_fail(self, user_id: int) -> None:
        """登录成功后清零连续失败次数（REQ-019）。"""
        self._db.execute(
            "UPDATE user SET fail_count = 0, lock_until = NULL WHERE id = ?", (user_id,)
        )

    def mark_cancelled(self, user_id: int, now: datetime) -> None:
        """注销：打标记、释放手机号（REQ-033）。"""
        self._db.execute(
            "UPDATE user SET status = ?, cancelled_at = ?, phone = NULL WHERE id = ?",
            (UserStatus.CANCELLED.value, iso(now), user_id),
        )
