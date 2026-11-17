# -*- coding: utf-8 -*-
"""领域异常层次：业务规则违反时抛出，由接口层统一转换为用户提示。

领域服务只抛本模块的异常，不抛数据库原生异常（唯一约束冲突等由仓储层
翻译成 :class:`ConflictError`），保证接口层不需要感知存储实现。
"""

from __future__ import annotations


class DomainError(Exception):
    """领域异常基类：message 直接面向用户展示。"""


class NotFoundError(DomainError):
    """目标对象不存在，或对当前用户不可见（不可见与不存在不区分，REQ-002）。"""


class PermissionDeniedError(DomainError):
    """越权操作：当前角色不允许执行该操作（REQ-002）。"""


class AuthError(DomainError):
    """登录/验证码/锁定等认证相关失败（REQ-001、REQ-019、REQ-031）。"""


class IllegalTransitionError(DomainError):
    """状态机拒绝的转换：当前状态不允许该动作（REQ-005、REQ-013）。"""


class ValidationError(DomainError):
    """参数校验失败：价格、图片、评价分数等不满足规则（REQ-014、REQ-025、REQ-027）。"""


class ConflictError(DomainError):
    """唯一性约束冲突：重复用户名/手机号/预约/候补/评价/请求等（REQ-012、REQ-013、REQ-015）。"""
