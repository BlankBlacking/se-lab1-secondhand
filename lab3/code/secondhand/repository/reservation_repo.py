# -*- coding: utf-8 -*-
"""预约仓储：预约与候补统一建模（status=候补中 即候补记录）。

有效预约唯一、候补顺位唯一、同买家同商品单一待处理候补等唯一性约束
全部由数据库部分唯一索引兜底（REQ-012、REQ-015、REQ-030）。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Iterable, Optional

from secondhand.domain.entities import Reservation
from secondhand.domain.enums import ReservationStatus
from secondhand.repository.database import Database
from secondhand.repository.timeutil import iso, parse_iso

_RESERVATION_COLUMNS = (
    "id, goods_id, buyer_id, status, position, extra_contact, seller_extra_contact,"
    " request_id, created_at, confirmed_at, completed_at"
)
_R_COLUMNS = ", ".join(f"r.{column}" for column in _RESERVATION_COLUMNS.split(", "))


def _row_to_reservation(row: sqlite3.Row) -> Reservation:
    return Reservation(
        id=row["id"],
        goods_id=row["goods_id"],
        buyer_id=row["buyer_id"],
        status=ReservationStatus(row["status"]),
        position=row["position"],
        extra_contact=row["extra_contact"],
        seller_extra_contact=row["seller_extra_contact"],
        request_id=row["request_id"],
        created_at=parse_iso(row["created_at"]),
        confirmed_at=parse_iso(row["confirmed_at"]),
        completed_at=parse_iso(row["completed_at"]),
    )


class ReservationRepository:
    """reservation 表数据访问（含候补队列操作）。"""

    def __init__(self, db: Database):
        self._db = db

    def create(
        self,
        goods_id: int,
        buyer_id: int,
        status: ReservationStatus,
        request_id: str,
        now: datetime,
        position: Optional[int] = None,
        extra_contact: Optional[str] = None,
    ) -> int:
        """插入一条预约/候补记录；唯一约束冲突抛 IntegrityError。"""
        cursor = self._db.execute(
            "INSERT INTO reservation (goods_id, buyer_id, status, position,"
            " extra_contact, request_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (goods_id, buyer_id, status.value, position, extra_contact, request_id,
             iso(now)),
        )
        return int(cursor.lastrowid)

    def get(self, reservation_id: int) -> Optional[Reservation]:
        """按主键查询。"""
        row = self._db.query_one(
            f"SELECT {_RESERVATION_COLUMNS} FROM reservation WHERE id = ?",
            (reservation_id,),
        )
        return _row_to_reservation(row) if row else None

    def find_active(self, goods_id: int) -> Optional[Reservation]:
        """查商品当前唯一有效预约（部分唯一索引保证至多一条）。"""
        row = self._db.query_one(
            f"SELECT {_RESERVATION_COLUMNS} FROM reservation"
            " WHERE goods_id = ? AND status IN ('waiting_confirm', 'confirmed')",
            (goods_id,),
        )
        return _row_to_reservation(row) if row else None

    def list_by_buyer(self, buyer_id: int) -> list[Reservation]:
        """买家全部预约（含候补），按创建时间倒序。"""
        rows = self._db.query_all(
            f"SELECT {_RESERVATION_COLUMNS} FROM reservation WHERE buyer_id = ?"
            " ORDER BY created_at DESC, id DESC",
            (buyer_id,),
        )
        return [_row_to_reservation(row) for row in rows]

    def list_by_goods(self, goods_id: int) -> list[Reservation]:
        """某商品的全部预约记录（含历史）。"""
        rows = self._db.query_all(
            f"SELECT {_RESERVATION_COLUMNS} FROM reservation WHERE goods_id = ?"
            " ORDER BY created_at DESC, id DESC",
            (goods_id,),
        )
        return [_row_to_reservation(row) for row in rows]

    def list_active_by_seller(self, seller_id: int) -> list[Reservation]:
        """卖家收到的全部有效预约（待确认 + 已确认）。"""
        rows = self._db.query_all(
            f"SELECT {_R_COLUMNS} FROM reservation r"
            " JOIN goods g ON g.id = r.goods_id WHERE g.seller_id = ?"
            " AND r.status IN ('waiting_confirm', 'confirmed')"
            " ORDER BY r.created_at, r.id",
            (seller_id,),
        )
        return [_row_to_reservation(row) for row in rows]

    def list_by_seller(self, seller_id: int) -> list[Reservation]:
        """卖家商品上的全部预约记录（含历史），按创建时间倒序。"""
        rows = self._db.query_all(
            f"SELECT {_R_COLUMNS} FROM reservation r"
            " JOIN goods g ON g.id = r.goods_id WHERE g.seller_id = ?"
            " ORDER BY r.created_at DESC, r.id DESC",
            (seller_id,),
        )
        return [_row_to_reservation(row) for row in rows]

    def list_completed_by_user(self, user_id: int) -> list[Reservation]:
        """用户作为买家或卖家的已完成交易（用于评价入口）。"""
        rows = self._db.query_all(
            f"SELECT {_R_COLUMNS} FROM reservation r"
            " JOIN goods g ON g.id = r.goods_id WHERE r.status = 'completed'"
            " AND (r.buyer_id = ? OR g.seller_id = ?)"
            " ORDER BY r.completed_at DESC, r.id DESC",
            (user_id, user_id),
        )
        return [_row_to_reservation(row) for row in rows]

    def has_active_as_buyer(self, buyer_id: int) -> bool:
        """用户是否存在未完成的有效预约（注销前置检查，REQ-033）。"""
        row = self._db.query_one(
            "SELECT 1 FROM reservation WHERE buyer_id = ?"
            " AND status IN ('waiting_confirm', 'confirmed') LIMIT 1",
            (buyer_id,),
        )
        return row is not None

    def update_status(
        self, reservation_id: int, status: ReservationStatus, now: datetime
    ) -> None:
        """更新预约状态（调用方保证状态机已校验）。"""
        self._db.execute(
            "UPDATE reservation SET status = ? WHERE id = ?",
            (status.value, reservation_id),
        )

    def update_position(self, reservation_id: int, position: Optional[int]) -> None:
        """更新候补顺位；递补成功后置 NULL。"""
        self._db.execute(
            "UPDATE reservation SET position = ? WHERE id = ?",
            (position, reservation_id),
        )

    def mark_confirmed(self, reservation_id: int, now: datetime) -> None:
        """记录卖家确认时间（REQ-011）。"""
        self._db.execute(
            "UPDATE reservation SET confirmed_at = ? WHERE id = ?",
            (iso(now), reservation_id),
        )

    def set_seller_extra_contact(self, reservation_id: int, contact: str) -> None:
        """卖家确认时另填的联系方式（REQ-024）。"""
        self._db.execute(
            "UPDATE reservation SET seller_extra_contact = ? WHERE id = ?",
            (contact, reservation_id),
        )

    def mark_completed(self, reservation_id: int, now: datetime) -> None:
        """记录交易完成时间（REQ-011）。"""
        self._db.execute(
            "UPDATE reservation SET completed_at = ? WHERE id = ?",
            (iso(now), reservation_id),
        )

    def first_waitlist(self, goods_id: int) -> Optional[Reservation]:
        """候补队列第一顺位。"""
        row = self._db.query_one(
            f"SELECT {_RESERVATION_COLUMNS} FROM reservation"
            " WHERE goods_id = ? AND status = 'waitlist'"
            " ORDER BY position LIMIT 1",
            (goods_id,),
        )
        return _row_to_reservation(row) if row else None

    def list_waitlist(self, goods_id: int) -> list[Reservation]:
        """候补队列按顺位排序。"""
        rows = self._db.query_all(
            f"SELECT {_RESERVATION_COLUMNS} FROM reservation"
            " WHERE goods_id = ? AND status = 'waitlist' ORDER BY position",
            (goods_id,),
        )
        return [_row_to_reservation(row) for row in rows]

    def next_position(self, goods_id: int) -> int:
        """计算新候补者顺位 = 当前队尾 + 1（REQ-030）。"""
        row = self._db.query_one(
            "SELECT COALESCE(MAX(position), 0) AS m FROM reservation"
            " WHERE goods_id = ? AND status = 'waitlist'",
            (goods_id,),
        )
        return int(row["m"]) + 1 if row else 1

    def shift_positions(self, goods_id: int, start_from: int = 2) -> None:
        """候补顺位整体前移 1（递补后压缩队列，REQ-030）。

        两步更新：先取负（不触发部分唯一索引冲突），再 ``-position - 1``
        得到前移后的连续顺位，保证 UNIQUE(goods_id, position) 始终满足。
        """
        self._db.execute(
            "UPDATE reservation SET position = -position"
            " WHERE goods_id = ? AND status = 'waitlist' AND position >= ?",
            (goods_id, start_from),
        )
        self._db.execute(
            "UPDATE reservation SET position = -position - 1"
            " WHERE goods_id = ? AND status = 'waitlist' AND position < 0",
            (goods_id,),
        )

    def void_waitlist(self, goods_id: int) -> int:
        """商品下架/违规下架/交易完成时，候补队列整体作废（REQ-030）。"""
        cursor = self._db.execute(
            "UPDATE reservation SET status = ?, position = NULL"
            " WHERE goods_id = ? AND status = 'waitlist'",
            (ReservationStatus.VOID.value, goods_id),
        )
        return cursor.rowcount
