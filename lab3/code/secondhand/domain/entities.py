# -*- coding: utf-8 -*-
"""领域实体：与实验二类图（图 2.3a）一一对应的不可变数据类。

价格字段使用 :attr:`price_cents`（分为单位整数）存储，等价于设计中的
``DECIMAL(10,2)``，在 Python 层完成两位小数校验后转为整数，避免浮点误差
（REQ-014）。候补队列在设计类图中是独立实体 WaitlistEntry，实现时与预约
统一为一张 reservation 表（status = 候补中），与预约状态图（图 2.4b）一致，
顺位即 position 字段——这一实现差异在 README 与实验报告中说明。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from secondhand.domain.enums import (
    CodePurpose,
    GoodsStatus,
    LogAction,
    ReservationStatus,
    Role,
    UserStatus,
)


@dataclass(frozen=True)
class User:
    """用户账号（REQ-001、REQ-019、REQ-031～033）。"""

    id: int
    username: str
    password_hash: str
    salt: str
    phone: Optional[str]
    role: Role
    status: UserStatus
    fail_count: int = 0
    lock_until: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    @property
    def is_cancelled(self) -> bool:
        """账号是否已注销。"""
        return self.status is UserStatus.CANCELLED

    @property
    def is_admin(self) -> bool:
        """是否为管理员。"""
        return self.role is Role.ADMIN

    @property
    def is_locked(self) -> bool:
        """是否处于连续失败锁定期内（REQ-019）。"""
        return self.lock_until is not None and self.lock_until > datetime.now()


@dataclass(frozen=True)
class Category:
    """商品分类：只停用不删除（REQ-028）。"""

    id: int
    name: str
    enabled: bool
    sort_no: int = 0


@dataclass(frozen=True)
class Goods:
    """商品（REQ-003～007、REQ-014、REQ-022、REQ-029）。"""

    id: int
    seller_id: int
    category_id: int
    title: str
    description: str
    price_cents: int
    status: GoodsStatus
    reject_reason: Optional[str] = None
    violation_reason: Optional[str] = None
    published_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass(frozen=True)
class GoodsImage:
    """商品图片元数据：0～12 张、单张 ≤5MB、仅 jpg/png（REQ-027）。"""

    id: int
    goods_id: int
    url: str
    size_bytes: int
    content_type: str
    sort_no: int = 0


@dataclass(frozen=True)
class Reservation:
    """预约：有效预约唯一由部分唯一索引兜底（REQ-012、REQ-015）。"""

    id: int
    goods_id: int
    buyer_id: int
    status: ReservationStatus
    request_id: str
    position: Optional[int] = None
    extra_contact: Optional[str] = None
    seller_extra_contact: Optional[str] = None
    created_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    @property
    def is_active(self) -> bool:
        """是否有效预约：待卖家确认或已确认。"""
        return self.status in ReservationStatus.active_states()

    @property
    def is_waitlist(self) -> bool:
        """是否为候补记录。"""
        return self.status is ReservationStatus.WAITLIST


@dataclass(frozen=True)
class Review:
    """评价：关联已完成交易（预约）而非商品，双方各一条（REQ-025、REQ-026）。"""

    id: int
    reservation_id: int
    reviewer_id: int
    reviewee_id: int
    score: int
    comment: str
    created_at: Optional[datetime] = None


@dataclass(frozen=True)
class OperationLog:
    """关键操作日志：失败也要记录（REQ-017、REQ-023）。"""

    id: int
    operator_id: Optional[int]
    action: LogAction
    target_type: str
    target_id: Optional[int]
    result: bool
    fail_reason: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass(frozen=True)
class SmsCode:
    """短信验证码：注册/改号双重验证（REQ-031、REQ-032）。"""

    id: int
    phone: str
    code: str
    purpose: CodePurpose
    expire_at: datetime
    used_at: Optional[datetime] = None


@dataclass(frozen=True)
class IdempotencyRecord:
    """幂等记录：保存首次请求的结果快照，重放时原样返回（REQ-013）。"""

    request_id: str
    result_json: str
    created_at: datetime


@dataclass(frozen=True)
class GoodsQuery:
    """商品查询条件对象（REQ-008）：未填的条件为 None，不参与过滤。"""

    keyword: Optional[str] = None
    category_id: Optional[int] = None
    price_min_cents: Optional[int] = None
    price_max_cents: Optional[int] = None
    status: Optional[GoodsStatus] = field(default=None)
    seller_id: Optional[int] = None


@dataclass(frozen=True)
class LogQuery:
    """日志查询条件对象（REQ-017）。"""

    operator_id: Optional[int] = None
    action: Optional[LogAction] = None
    start: Optional[datetime] = None
    end: Optional[datetime] = None
