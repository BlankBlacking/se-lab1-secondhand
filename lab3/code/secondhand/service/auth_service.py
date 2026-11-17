# -*- coding: utf-8 -*-
"""账号服务：注册、登录（锁定）、短信验证、改手机号、注销。

对应实验二类图（图 2.3b）的 AuthService。所有密码只以 PBKDF2 摘要保存
（REQ-019）；连续 5 次密码错误锁定 10 分钟；注销前检查未完成预约（REQ-033）。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Optional

from secondhand.domain.entities import User
from secondhand.domain.enums import CodePurpose, LogAction
from secondhand.domain.errors import AuthError, ConflictError, NotFoundError, ValidationError
from secondhand.repository.goods_repo import GoodsRepository
from secondhand.repository.reservation_repo import ReservationRepository
from secondhand.repository.user_repo import UserRepository
from secondhand.service.log_service import LogService
from secondhand.service.password import hash_password, verify_password
from secondhand.service.sms_service import SmsService, validate_phone

_MAX_FAIL_COUNT = 5
_LOCK_MINUTES = 10
_MIN_PASSWORD_LENGTH = 6


class AuthService:
    """账号与权限模块的业务规则。"""

    def __init__(
        self,
        user_repo: UserRepository,
        reservation_repo: ReservationRepository,
        goods_repo: GoodsRepository,
        sms_service: SmsService,
        log_service: LogService,
        clock,
    ):
        self._users = user_repo
        self._reservations = reservation_repo
        self._goods = goods_repo
        self._sms = sms_service
        self._log = log_service
        self._clock = clock

    def send_code(self, phone: str, purpose: CodePurpose) -> str:
        """发送验证码，返回验证码内容（Mock 网关模式下供界面展示）。"""
        return self._sms.send_code(phone, purpose)

    def register(self, username: str, password: str, phone: str, code: str) -> User:
        """注册：用户名/密码/手机号/验证码校验（REQ-001、REQ-031）。"""
        username = (username or "").strip()
        if not username:
            raise ValidationError("用户名不能为空")
        if len(password or "") < _MIN_PASSWORD_LENGTH:
            raise ValidationError(f"密码长度至少 {_MIN_PASSWORD_LENGTH} 位")
        phone = validate_phone(phone)
        self._sms.verify(phone, CodePurpose.REGISTER, code)
        password_hash, salt = hash_password(password)
        try:
            user_id = self._users.create(username, password_hash, salt, phone, self._clock())
        except sqlite3.IntegrityError:
            raise ConflictError("用户名或手机号已被占用") from None
        self._log.record(LogAction.REGISTER, user_id, "user", user_id)
        user = self._users.get(user_id)
        if user is None:  # 理论上不可能，防御性兜底
            raise NotFoundError("注册失败")
        return user

    def login(self, username: str, password: str) -> User:
        """登录：校验密码、处理连续失败锁定，失败都记日志（REQ-019）。"""
        username = (username or "").strip()
        user = self._users.get_by_username(username)
        if user is None:
            self._log.record(LogAction.LOGIN_FAILED, None, "user", None,
                             result=False, fail_reason="用户名或密码错误")
            raise AuthError("用户名或密码错误")
        if user.is_cancelled:
            self._log.record(LogAction.LOGIN_FAILED, user.id, "user", user.id,
                             result=False, fail_reason="账号已注销")
            raise AuthError("该账号已注销，不能登录")
        if self._is_locked(user):
            self._log.record(LogAction.LOGIN_FAILED, user.id, "user", user.id,
                             result=False, fail_reason="账号处于锁定期")
            raise AuthError("连续失败次数过多，账号已锁定 10 分钟，请稍后再试")
        if not verify_password(password or "", user.salt, user.password_hash):
            self._on_login_fail(user)
            raise AuthError("用户名或密码错误")
        self._users.reset_fail(user.id)
        return self._users.get(user.id) or user

    def change_phone(
        self, user_id: int, new_phone: str, old_code: str, new_code: str
    ) -> None:
        """修改注册手机号：旧号、新号双重验证，成功后旧号释放（REQ-032）。"""
        user = self._require_user(user_id)
        if user.phone is None:
            raise AuthError("当前账号没有绑定手机号")
        new_phone = validate_phone(new_phone)
        if new_phone == user.phone:
            raise ValidationError("新手机号与当前手机号相同")
        self._sms.verify(user.phone, CodePurpose.CHANGE_PHONE_OLD, old_code)
        self._sms.verify(new_phone, CodePurpose.CHANGE_PHONE_NEW, new_code)
        taken = self._users.get_by_phone(new_phone)
        if taken is not None and taken.id != user_id:
            raise ConflictError("新手机号已被其他账号占用")
        try:
            self._users.update_phone(user_id, new_phone)
        except sqlite3.IntegrityError:
            raise ConflictError("新手机号已被其他账号占用") from None
        self._log.record(LogAction.CHANGE_PHONE, user_id, "user", user_id)

    def cancel_account(self, user_id: int) -> None:
        """注销账号：存在未完成预约时拒绝（REQ-033 的假设口径）。"""
        user = self._require_user(user_id)
        if self._reservations.has_active_as_buyer(user.id):
            raise ConflictError("您还有未完成的预约，请先处理后再注销")
        if self._goods.has_active_reservation_for_seller(user.id):
            raise ConflictError("您的商品存在有效预约，请先处理后再注销")
        self._users.mark_cancelled(user.id, self._clock())
        self._log.record(LogAction.CANCEL_ACCOUNT, user.id, "user", user.id)

    def get_user(self, user_id: int) -> Optional[User]:
        """按主键取用户。"""
        return self._users.get(user_id)

    def _require_user(self, user_id: int) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError("用户不存在")
        return user

    def _is_locked(self, user: User) -> bool:
        """是否处于连续失败锁定期内（REQ-019）。"""
        return user.lock_until is not None and user.lock_until > self._clock()

    def _on_login_fail(self, user: User) -> None:
        """记录一次登录失败；第 5 次起锁定 10 分钟（REQ-019）。"""
        fail_count = user.fail_count + 1
        lock_until: Optional[datetime] = None
        if fail_count >= _MAX_FAIL_COUNT:
            lock_until = self._clock() + timedelta(minutes=_LOCK_MINUTES)
        self._users.update_fail(user.id, fail_count, lock_until)
        reason = "用户名或密码错误"
        if fail_count >= _MAX_FAIL_COUNT:
            reason += f"，连续失败 {fail_count} 次，已锁定 {_LOCK_MINUTES} 分钟"
        else:
            reason += f"（连续失败 {fail_count} 次）"
        self._log.record(LogAction.LOGIN_FAILED, user.id, "user", user.id,
                         result=False, fail_reason=reason)
