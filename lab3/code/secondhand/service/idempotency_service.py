# -*- coding: utf-8 -*-
"""幂等服务：同一请求重复提交时回放首次结果，不产生第二条预约（REQ-013）。

实现：request_id 为幂等表主键。首次处理时先 INSERT 占位（与业务同事务，
业务失败则整体回滚，允许重试）；成功后把结果快照写回。重复提交命中主键
冲突时读取快照原样返回。快照为空说明请求仍在处理中（并发窗口），此时
拒绝而不是返回空结果。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Optional

from secondhand.domain.errors import ConflictError
from secondhand.repository.aux_repos import IdempotencyRepository


class IdempotencyService:
    """幂等登记与结果回放。"""

    def __init__(self, idem_repo: IdempotencyRepository, clock):
        self._repo = idem_repo
        self._clock = clock

    def try_begin(self, request_id: str) -> Optional[dict]:
        """登记请求；若该请求已处理过则返回首次结果快照（dict）。

        返回 None 表示首次处理，调用方继续执行业务；返回 dict 表示重放，
        调用方应立即原样返回该快照。
        """
        try:
            self._repo.insert_pending(request_id, self._clock())
            return None
        except sqlite3.IntegrityError:
            record = self._repo.get(request_id)
            if record is None:
                raise ConflictError("幂等登记冲突") from None
            snapshot = json.loads(record.result_json)
            if not snapshot:
                raise ConflictError("同一请求正在处理中，请稍后查看结果") from None
            return snapshot

    def complete(self, request_id: str, snapshot: dict) -> None:
        """把首次处理的结果快照写回幂等表。"""
        self._repo.save_result(
            request_id, json.dumps(snapshot, ensure_ascii=False, default=str)
        )
