# -*- coding: utf-8 -*-
"""SQLite 连接管理与表结构（对应实验二部署图中的 MySQL 8）。

设计中的 MySQL 特性在本实现中等价替换（实验三允许与实验二设计不一致）：

- ``SELECT ... FOR UPDATE`` 行锁 → ``BEGIN IMMEDIATE`` 写事务：SQLite 同一时刻
  只有一个写事务，事务开始即取得写锁，事务内“先读后判再写”等价于先锁后判；
- 生成列 + ``UNIQUE(goods_id, active_flag)`` → **部分唯一索引**
  ``UNIQUE(reservation.goods_id) WHERE status IN (待卖家确认, 已确认)``
  （REQ-012 的数据库兜底，语义完全相同）；
- ``REQUIRES_NEW`` 独立日志事务 → 业务回滚后在**新事务**中写失败日志。

连接以 ``isolation_level=None``（自动提交）打开，单条 DML 立即生效；
只有通过 :meth:`Database.immediate` 包裹的语句才进入显式事务。
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from secondhand.domain.enums import Role, UserStatus
from secondhand.service.password import hash_password

_SCHEMA: str = """
CREATE TABLE IF NOT EXISTS user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    phone         TEXT UNIQUE,
    role          TEXT NOT NULL,
    status        TEXT NOT NULL,
    fail_count    INTEGER NOT NULL DEFAULT 0,
    lock_until    TEXT,
    cancelled_at  TEXT,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS category (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL UNIQUE,
    enabled INTEGER NOT NULL DEFAULT 1,
    sort_no INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS goods (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    seller_id        INTEGER NOT NULL REFERENCES user(id),
    category_id      INTEGER NOT NULL REFERENCES category(id),
    title            TEXT NOT NULL,
    description      TEXT NOT NULL DEFAULT '',
    price_cents      INTEGER NOT NULL,
    status           TEXT NOT NULL,
    reject_reason    TEXT,
    violation_reason TEXT,
    published_at     TEXT,
    completed_at     TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS goods_image (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    goods_id     INTEGER NOT NULL REFERENCES goods(id),
    url          TEXT NOT NULL,
    size_bytes   INTEGER NOT NULL,
    content_type TEXT NOT NULL,
    sort_no      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS reservation (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    goods_id             INTEGER NOT NULL REFERENCES goods(id),
    buyer_id             INTEGER NOT NULL REFERENCES user(id),
    status               TEXT NOT NULL,
    position             INTEGER,
    extra_contact        TEXT,
    seller_extra_contact TEXT,
    request_id           TEXT NOT NULL UNIQUE,
    created_at           TEXT NOT NULL,
    confirmed_at         TEXT,
    completed_at         TEXT
);
-- 有效预约唯一（REQ-012 数据库兜底）
CREATE UNIQUE INDEX IF NOT EXISTS uq_res_active
    ON reservation(goods_id) WHERE status IN ('waiting_confirm', 'confirmed');
-- 同一买家对同一商品最多一条待处理候补（REQ-015/030）
CREATE UNIQUE INDEX IF NOT EXISTS uq_waitlist_buyer
    ON reservation(goods_id, buyer_id) WHERE status = 'waitlist';
-- 同一商品候补顺位唯一（REQ-030）
CREATE UNIQUE INDEX IF NOT EXISTS uq_waitlist_position
    ON reservation(goods_id, position) WHERE status = 'waitlist';

CREATE TABLE IF NOT EXISTS review (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    reservation_id INTEGER NOT NULL REFERENCES reservation(id),
    reviewer_id    INTEGER NOT NULL REFERENCES user(id),
    reviewee_id    INTEGER NOT NULL REFERENCES user(id),
    score          INTEGER NOT NULL,
    comment        TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL,
    UNIQUE(reservation_id, reviewer_id)
);

CREATE TABLE IF NOT EXISTS operation_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    operator_id INTEGER,
    action      TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id   INTEGER,
    result      INTEGER NOT NULL,
    fail_reason TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sms_code (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    phone     TEXT NOT NULL,
    code      TEXT NOT NULL,
    purpose   TEXT NOT NULL,
    expire_at TEXT NOT NULL,
    used_at   TEXT
);

CREATE TABLE IF NOT EXISTS idempotency (
    request_id  TEXT PRIMARY KEY,
    result_json TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
"""


class Database:
    """持有单个 SQLite 连接，提供自动提交 DML 与显式写事务。"""

    def __init__(self, path: str | Path):
        self.path = str(path)
        self._conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        self._conn.isolation_level = None  # 自动提交模式
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA busy_timeout = 30000")
        self._conn.executescript(_SCHEMA)

    @contextmanager
    def immediate(self) -> Iterator[None]:
        """BEGIN IMMEDIATE 写事务：进入即取得写锁，异常回滚（REQ-020）。

        同一连接上不允许嵌套调用；领域服务一个公开方法内至多进入一次。
        """
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._conn.execute("COMMIT")
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        """执行单条语句（自动提交模式下立即生效）。"""
        return self._conn.execute(sql, params)

    def query_one(self, sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        """查询至多一行，无结果返回 None。"""
        cursor = self._conn.execute(sql, params)
        return cursor.fetchone()

    def query_all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        """查询全部结果。"""
        cursor = self._conn.execute(sql, params)
        return cursor.fetchall()

    def seed_defaults(self) -> None:
        """首次建库时写入管理员账号与默认分类（仅演示/测试用）。"""
        now = "2026-01-01T00:00:00"
        admin = self.query_one("SELECT id FROM user WHERE username = ?", ("admin",))
        if admin is None:
            password_hash, salt = hash_password("admin123456")
            self.execute(
                "INSERT INTO user (username, password_hash, salt, phone, role, status,"
                " created_at) VALUES (?, ?, ?, NULL, ?, ?, ?)",
                ("admin", password_hash, salt, Role.ADMIN.value, UserStatus.ACTIVE.value, now),
            )
        for sort_no, name in enumerate(("数码产品", "书籍资料", "生活用品"), start=1):
            exists = self.query_one("SELECT id FROM category WHERE name = ?", (name,))
            if exists is None:
                self.execute(
                    "INSERT INTO category (name, enabled, sort_no) VALUES (?, 1, ?)",
                    (name, sort_no),
                )

    def close(self) -> None:
        """关闭连接。"""
        self._conn.close()
