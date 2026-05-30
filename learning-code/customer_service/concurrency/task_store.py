"""
?????2026-05-31
????v0.2.0
??????? 17 - ???????????????? 20 - ?? worker ????
?????
1. ?? InMemoryTaskStore??????????????????
2. ??? tenant ???????
3. ?????? TTL???? worker ???????
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus


@dataclass(frozen=True)
class _StoredResult:
    """??????????"""

    result: TaskResult
    expires_at: float


class InMemoryTaskStore:
    """???????????????????"""

    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        self.clock = clock or time.time
        self._tasks: dict[tuple[str, str], ChatTask] = {}
        self._results: dict[tuple[str, str], _StoredResult] = {}

    def save_task(self, task: ChatTask) -> ChatTask:
        """????????????"""
        self._tasks[(task.tenant_id, task.id)] = task
        return task

    def update_task_status(
        self,
        *,
        tenant_id: str,
        task_id: str,
        status: TaskStatus,
        error: str | None = None,
    ) -> ChatTask | None:
        """??????????????? None?"""
        key = (tenant_id, task_id)
        task = self._tasks.get(key)
        if task is None:
            return None
        updated = task.with_status(status, error=error)
        self._tasks[key] = updated
        return updated

    def get_task(self, *, tenant_id: str, task_id: str) -> ChatTask | None:
        """? tenant ? task_id ?????"""
        return self._tasks.get((tenant_id, task_id))

    def save_result(
        self,
        *,
        tenant_id: str,
        task_id: str,
        result: TaskResult,
        ttl_seconds: int,
    ) -> TaskResult:
        """???????????????? succeeded?"""
        key = (tenant_id, task_id)
        self._results[key] = _StoredResult(
            result=result,
            expires_at=self.clock() + ttl_seconds,
        )
        task = self._tasks.get(key)
        if task is not None:
            self._tasks[key] = task.with_status(TaskStatus.SUCCEEDED)
        return result

    def get_result(self, *, tenant_id: str, task_id: str) -> TaskResult | None:
        """? tenant ? task_id ??????????????"""
        key = (tenant_id, task_id)
        stored = self._results.get(key)
        if stored is None:
            return None
        if stored.expires_at <= self.clock():
            self._results.pop(key, None)
            return None
        return stored.result
# 学习说明：v0.2.0 高并发结构
# 这个学习镜像文件用于理解运行版代码，不作为生产部署来源。
# async 表示 API 入口尽快返回；Redis 用于队列、状态、限流和结果共享。
# 队列用于削峰和背压；worker 用于执行 LLM 慢任务；限流用于保护全局和租户级并发。
# 调试建议：先跑对应 pytest，再看任务状态、队列长度、Redis 健康状态和 limiter snapshot。
