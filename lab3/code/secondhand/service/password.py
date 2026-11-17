# -*- coding: utf-8 -*-
"""密码单向摘要：PBKDF2-HMAC-SHA256，不保存可还原的明文（REQ-019）。"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Tuple

_ITERATIONS: int = 200_000


def hash_password(password: str, salt: str | None = None) -> Tuple[str, str]:
    """生成 ``(哈希, 盐)``；不传盐时随机生成 16 字节盐。"""
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), _ITERATIONS
    )
    return digest.hex(), salt


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    """恒时比较，验证密码是否与保存的摘要一致。"""
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), _ITERATIONS
    )
    return hmac.compare_digest(digest.hex(), expected_hash)
