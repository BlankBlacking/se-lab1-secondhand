# -*- coding: utf-8 -*-
"""时间与枚举的存储转换工具。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional


def iso(dt: Optional[datetime]) -> Optional[str]:
    """datetime → ISO 字符串（数据库存储格式）。"""
    return dt.isoformat(timespec="seconds") if dt else None


def parse_iso(value: Optional[str]) -> Optional[datetime]:
    """ISO 字符串 → datetime，空值返回 None。"""
    return datetime.fromisoformat(value) if value else None


def parse_price_cents(text: str) -> int:
    """把用户输入的“元”价格字符串转为分（整数），非法格式抛 ValueError。

    规则（REQ-014）：必须大于 0，且最多两位小数。空串返回 0 表示未填写。
    """
    text = (text or "").strip()
    if not text:
        return 0
    parts = text.split(".")
    if len(parts) > 2:
        raise ValueError("价格格式不合法")
    if not parts[0].lstrip("-").isdigit():
        raise ValueError("价格格式不合法")
    yuan = int(parts[0])
    if len(parts) == 2:
        frac = parts[1]
        if not frac.isdigit() or len(frac) > 2:
            raise ValueError("价格最多两位小数")
        cents = int(frac) if len(frac) == 2 else int(frac) * 10
    else:
        cents = 0
    total = yuan * 100 + cents
    if total <= 0:
        raise ValueError("价格必须大于 0")
    return total


def format_price(cents: int) -> str:
    """分 → “元”展示字符串（保留两位小数）。"""
    return f"{cents // 100}.{cents % 100:02d}"
