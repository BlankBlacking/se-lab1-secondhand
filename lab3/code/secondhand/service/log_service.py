# -*- coding: utf-8 -*-
"""操作日志服务：成功/失败都留痕（REQ-017、REQ-023）。

成功日志随业务事务一起提交（与业务同生共死）；失败日志在业务回滚后由
调用方在新事务中补记——单条 INSERT 在自动提交模式下即时落库，不受
业务回滚影响，等价于设计中的 REQUIRES_NEW 独立日志事务。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from secondhand.domain.entities import LogQuery, OperationLog
from secondhand.domain.enums import LogAction
from secondhand.repository.aux_repos import LogRepository


class LogService:
    """operation_log 的写入与查询。"""

    def __init__(self, log_repo: LogRepository, clock):
        self._repo = log_repo
        self._clock = clock

    def record(
        self,
        action: LogAction,
        operator_id: Optional[int],
        target_type: str,
        target_id: Optional[int] = None,
        result: bool = True,
        fail_reason: Optional[str] = None,
    ) -> None:
        """写一条日志。"""
        self._repo.insert(
            action=action,
            operator_id=operator_id,
            target_type=target_type,
            target_id=target_id,
            result=result,
            fail_reason=fail_reason,
            now=self._clock(),
        )

    def record_failure(
        self,
        action: LogAction,
        operator_id: Optional[int],
        target_type: str,
        target_id: Optional[int],
        error: Exception,
    ) -> None:
        """业务失败后补记失败日志（在业务事务之外调用）。"""
        self.record(
            action=action,
            operator_id=operator_id,
            target_type=target_type,
            target_id=target_id,
            result=False,
            fail_reason=str(error),
        )

    def query(self, query: LogQuery) -> list[OperationLog]:
        """按操作者/时间范围/类型查询（管理员专用，权限在接口层校验）。"""
        return self._repo.query(query)

    @staticmethod
    def now_text() -> str:
        """当前时间字符串（供查询界面默认值使用）。"""
        return datetime.now().isoformat(timespec="seconds")
