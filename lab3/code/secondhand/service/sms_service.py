# -*- coding: utf-8 -*-
"""短信验证码：发送接口 + 课程环境的 Mock 实现（REQ-031、REQ-032）。

``SmsSender`` 是网关抽象（实验二组件图中的“短信网关”）；课程环境没有真实
网关，使用 :class:`ConsoleSmsSender` 把短信内容打印到控制台（GUI 模式下由
界面弹出验证码提示），接口位置留给真实网关，验证码逻辑（落库/有效期/
一次性）与网关无关，可独立测试。
"""

from __future__ import annotations

import random
import re
from datetime import timedelta
from typing import Protocol

from secondhand.domain.enums import CodePurpose
from secondhand.domain.errors import AuthError, ValidationError
from secondhand.repository.aux_repos import SmsCodeRepository

_PHONE_PATTERN = re.compile(r"^1\d{10}$")
_CODE_TTL_MINUTES = 5


class SmsSender(Protocol):
    """短信网关抽象：真实实现可替换为第三方短信服务。"""

    def send(self, phone: str, content: str) -> None:
        """向手机号发送短信内容。"""


class ConsoleSmsSender:
    """Mock 实现：打印到控制台（演示环境用）。"""

    def send(self, phone: str, content: str) -> None:
        """打印模拟短信。"""
        print(f"[模拟短信 → {phone}] {content}")


def validate_phone(phone: str) -> str:
    """校验手机号格式（11 位、1 开头），非法抛 ValidationError。"""
    phone = (phone or "").strip()
    if not _PHONE_PATTERN.match(phone):
        raise ValidationError("手机号格式不合法（应为 11 位数字）")
    return phone


class SmsService:
    """验证码生命周期：生成、发送（Mock）、校验、一次性使用。"""

    def __init__(
        self,
        sms_repo: SmsCodeRepository,
        sender: SmsSender,
        clock,
    ):
        self._repo = sms_repo
        self._sender = sender
        self._clock = clock

    def send_code(self, phone: str, purpose: CodePurpose) -> str:
        """生成 6 位验证码、落库并发送；返回验证码供 Mock 界面展示。"""
        phone = validate_phone(phone)
        code = f"{random.randrange(0, 1_000_000):06d}"
        expire_at = self._clock() + timedelta(minutes=_CODE_TTL_MINUTES)
        self._repo.create(phone, code, purpose, expire_at)
        self._sender.send(phone, f"【二手交易】您的验证码是 {code}，"
                                 f"{_CODE_TTL_MINUTES} 分钟内有效。")
        return code

    def verify(self, phone: str, purpose: CodePurpose, code: str) -> None:
        """校验验证码：未使用、未过期且与最近一条匹配，成功后标记已使用。"""
        phone = validate_phone(phone)
        record = self._repo.find_valid(phone, purpose, self._clock())
        if record is None or record.code != (code or "").strip():
            raise AuthError("验证码错误或已过期")
        self._repo.mark_used(record.id, self._clock())
