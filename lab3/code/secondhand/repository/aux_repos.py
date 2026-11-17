# -*- coding: utf-8 -*-
"""评价、日志、验证码、幂等四个辅助仓储。"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Optional

from secondhand.domain.entities import (
    IdempotencyRecord,
    LogQuery,
    OperationLog,
    Review,
    SmsCode,
)
from secondhand.domain.enums import CodePurpose, LogAction
from secondhand.repository.database import Database
from secondhand.repository.timeutil import iso, parse_iso


class ReviewRepository:
    """review 表数据访问：同一交易同一评价人一条（REQ-025）。"""

    def __init__(self, db: Database):
        self._db = db

    def create(
        self,
        reservation_id: int,
        reviewer_id: int,
        reviewee_id: int,
        score: int,
        comment: str,
        now: datetime,
    ) -> int:
        """插入评价；重复评价由唯一约束兜底。"""
        cursor = self._db.execute(
            "INSERT INTO review (reservation_id, reviewer_id, reviewee_id, score,"
            " comment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (reservation_id, reviewer_id, reviewee_id, score, comment, iso(now)),
        )
        return int(cursor.lastrowid)

    def exists(self, reservation_id: int, reviewer_id: int) -> bool:
        """该评价人是否已对该交易评价过。"""
        row = self._db.query_one(
            "SELECT 1 FROM review WHERE reservation_id = ? AND reviewer_id = ? LIMIT 1",
            (reservation_id, reviewer_id),
        )
        return row is not None

    def scores_received(self, reviewee_id: int) -> list[int]:
        """被评价人收到的全部评价分数（REQ-026）。"""
        rows = self._db.query_all(
            "SELECT score FROM review WHERE reviewee_id = ?", (reviewee_id,)
        )
        return [int(row["score"]) for row in rows]


class LogRepository:
    """operation_log 表数据访问：失败也要记录（REQ-017、REQ-023）。"""

    def __init__(self, db: Database):
        self._db = db

    def insert(
        self,
        action: LogAction,
        operator_id: Optional[int],
        target_type: str,
        target_id: Optional[int],
        result: bool,
        fail_reason: Optional[str],
        now: datetime,
    ) -> None:
        """写一条日志（单条 INSERT，自动提交）。"""
        self._db.execute(
            "INSERT INTO operation_log (operator_id, action, target_type, target_id,"
            " result, fail_reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (operator_id, action.value, target_type, target_id, int(result),
             fail_reason, iso(now)),
        )

    def query(self, query: LogQuery) -> list[OperationLog]:
        """管理员按操作者/时间范围/类型查询（REQ-017）。"""
        sql = "SELECT * FROM operation_log WHERE 1 = 1"
        params: list = []
        if query.operator_id is not None:
            sql += " AND operator_id = ?"
            params.append(query.operator_id)
        if query.action is not None:
            sql += " AND action = ?"
            params.append(query.action.value)
        if query.start is not None:
            sql += " AND created_at >= ?"
            params.append(iso(query.start))
        if query.end is not None:
            sql += " AND created_at <= ?"
            params.append(iso(query.end))
        sql += " ORDER BY id DESC LIMIT 500"
        rows = self._db.query_all(sql, tuple(params))
        return [
            OperationLog(
                id=row["id"],
                operator_id=row["operator_id"],
                action=LogAction(row["action"]),
                target_type=row["target_type"],
                target_id=row["target_id"],
                result=bool(row["result"]),
                fail_reason=row["fail_reason"],
                created_at=parse_iso(row["created_at"]),
            )
            for row in rows
        ]


class SmsCodeRepository:
    """sms_code 表数据访问（REQ-031、REQ-032）。"""

    def __init__(self, db: Database):
        self._db = db

    def create(self, phone: str, code: str, purpose: CodePurpose, expire_at: datetime) -> None:
        """保存一条验证码。"""
        self._db.execute(
            "INSERT INTO sms_code (phone, code, purpose, expire_at)"
            " VALUES (?, ?, ?, ?)",
            (phone, code, purpose.value, iso(expire_at)),
        )

    def find_valid(
        self, phone: str, purpose: CodePurpose, now: datetime
    ) -> Optional[SmsCode]:
        """取该手机号该用途最近一条未使用且未过期的验证码。"""
        row = self._db.query_one(
            "SELECT * FROM sms_code WHERE phone = ? AND purpose = ? AND used_at IS NULL"
            " AND expire_at >= ? ORDER BY id DESC LIMIT 1",
            (phone, purpose.value, iso(now)),
        )
        if row is None:
            return None
        return SmsCode(
            id=row["id"],
            phone=row["phone"],
            code=row["code"],
            purpose=CodePurpose(row["purpose"]),
            expire_at=parse_iso(row["expire_at"]) or datetime.now(),
            used_at=parse_iso(row["used_at"]),
        )

    def mark_used(self, sms_code_id: int, now: datetime) -> None:
        """标记验证码已使用（一次性）。"""
        self._db.execute(
            "UPDATE sms_code SET used_at = ? WHERE id = ?", (iso(now), sms_code_id)
        )


class IdempotencyRepository:
    """idempotency 表数据访问：重放请求返回首次结果快照（REQ-013）。"""

    def __init__(self, db: Database):
        self._db = db

    def insert_pending(self, request_id: str, now: datetime) -> None:
        """登记请求；重复登记抛 IntegrityError，由服务层转为重放。"""
        self._db.execute(
            "INSERT INTO idempotency (request_id, result_json, created_at)"
            " VALUES (?, '{}', ?)",
            (request_id, iso(now)),
        )

    def get(self, request_id: str) -> Optional[IdempotencyRecord]:
        """取已有请求的结果快照。"""
        row = self._db.query_one(
            "SELECT * FROM idempotency WHERE request_id = ?", (request_id,)
        )
        if row is None:
            return None
        return IdempotencyRecord(
            request_id=row["request_id"],
            result_json=row["result_json"],
            created_at=parse_iso(row["created_at"]) or datetime.now(),
        )

    def save_result(self, request_id: str, result_json: str) -> None:
        """写入首次结果快照。"""
        self._db.execute(
            "UPDATE idempotency SET result_json = ? WHERE request_id = ?",
            (result_json, request_id),
        )
