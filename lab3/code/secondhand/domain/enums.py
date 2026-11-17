# -*- coding: utf-8 -*-
"""领域枚举：角色、账号状态、商品状态、预约状态、动作与验证码用途。

所有状态在数据库中保存为枚举的 value（英文小写），对外展示使用 :attr:`label`
中文标签。状态取值与实验一需求（REQ-005、REQ-009～013、REQ-030）一一对应。
"""

from __future__ import annotations

from enum import Enum

GOODS_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "pending": "待审核",
    "published": "已发布",
    "reserved": "已预约",
    "completed": "交易完成",
    "off_shelf": "已下架",
    "violation_off": "违规下架",
}

RESERVATION_STATUS_LABELS: dict[str, str] = {
    "waiting_confirm": "待卖家确认",
    "confirmed": "已确认",
    "completed": "已完成",
    "cancelled": "已取消",
    "refused": "已拒绝",
    "waitlist": "候补中",
    "void": "已作废",
}


class Role(str, Enum):
    """账号角色：普通用户注册后同时具备买家与卖家权限（REQ-001）。"""

    USER = "user"
    ADMIN = "admin"

    @property
    def label(self) -> str:
        """返回中文标签。"""
        return "管理员" if self is Role.ADMIN else "普通用户"


class UserStatus(str, Enum):
    """账号状态：注销只打标记不删除记录（REQ-033）。"""

    ACTIVE = "active"
    CANCELLED = "cancelled"

    @property
    def label(self) -> str:
        """返回中文标签。"""
        return "正常" if self is UserStatus.ACTIVE else "已注销"


class GoodsStatus(str, Enum):
    """商品七状态（REQ-005）。"""

    DRAFT = "draft"
    PENDING = "pending"
    PUBLISHED = "published"
    RESERVED = "reserved"
    COMPLETED = "completed"
    OFF_SHELF = "off_shelf"
    VIOLATION_OFF = "violation_off"

    @property
    def label(self) -> str:
        """返回中文标签。"""
        return GOODS_STATUS_LABELS[self.value]


class ReservationStatus(str, Enum):
    """预约七状态：候补队列统一建模为“候补中”状态（REQ-009～013、REQ-030）。"""

    WAITING_CONFIRM = "waiting_confirm"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REFUSED = "refused"
    WAITLIST = "waitlist"
    VOID = "void"

    @property
    def label(self) -> str:
        """返回中文标签。"""
        return RESERVATION_STATUS_LABELS[self.value]

    @classmethod
    def active_states(cls) -> tuple[ReservationStatus, ...]:
        """有效预约 = 待卖家确认 ∪ 已确认（REQ-012）。"""
        return (cls.WAITING_CONFIRM, cls.CONFIRMED)

    @classmethod
    def terminal_states(cls) -> tuple[ReservationStatus, ...]:
        """终态：进入后双方都不能再改变该预约（REQ-021）。"""
        return (cls.COMPLETED, cls.CANCELLED, cls.REFUSED, cls.VOID)


class GoodsAction(str, Enum):
    """商品状态机接受的动作。"""

    SUBMIT = "submit"
    APPROVE = "approve"
    REJECT = "reject"
    WITHDRAW = "withdraw"
    RESERVE = "reserve"
    RELEASE = "release"
    OFF_SHELF = "off_shelf"
    VIOLATE = "violate"
    MODIFY = "modify"
    COMPLETE = "complete"


class ReservationAction(str, Enum):
    """预约状态机接受的动作。"""

    CONFIRM = "confirm"
    REFUSE = "refuse"
    CANCEL = "cancel"
    COMPLETE = "complete"
    VOID = "void"
    PROMOTE = "promote"


class LogAction(str, Enum):
    """关键操作日志的动作类型（REQ-017）。"""

    LOGIN_FAILED = "login_failed"
    REGISTER = "register"
    CHANGE_PHONE = "change_phone"
    CANCEL_ACCOUNT = "cancel_account"
    SUBMIT = "submit"
    WITHDRAW = "withdraw"
    APPROVE = "approve"
    REJECT = "reject"
    MODIFY = "modify"
    ADJUST_CATEGORY = "adjust_category"
    OFF_SHELF = "off_shelf"
    VIOLATE = "violate"
    RESERVE = "reserve"
    CANCEL = "cancel"
    REFUSE = "refuse"
    CONFIRM = "confirm"
    COMPLETE = "complete"
    REVIEW = "review"

    @property
    def label(self) -> str:
        """返回中文标签。"""
        return {
            "login_failed": "登录失败",
            "register": "注册",
            "change_phone": "修改手机号",
            "cancel_account": "注销账号",
            "submit": "提交审核",
            "withdraw": "撤回",
            "approve": "审核通过",
            "reject": "审核驳回",
            "modify": "修改商品",
            "adjust_category": "调整分类",
            "off_shelf": "下架",
            "violate": "违规下架",
            "reserve": "预约",
            "cancel": "取消预约",
            "refuse": "拒绝预约",
            "confirm": "确认预约",
            "complete": "交易完成",
            "review": "评价",
        }[self.value]


class CodePurpose(str, Enum):
    """短信验证码用途（REQ-031、REQ-032）。"""

    REGISTER = "register"
    CHANGE_PHONE_OLD = "change_phone_old"
    CHANGE_PHONE_NEW = "change_phone_new"

    @property
    def label(self) -> str:
        """返回中文标签。"""
        return {
            "register": "注册",
            "change_phone_old": "修改手机号-旧号验证",
            "change_phone_new": "修改手机号-新号验证",
        }[self.value]
