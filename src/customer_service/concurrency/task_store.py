"""
开发日期：2026-05-31
版本号：v0.2.0
关联任务：阶段 17 任务存储、阶段 20 Worker 执行
功能变化：
1. 提供内存任务和结果存储，供本地运行与测试使用。
2. 按租户隔离任务，并以锁保护领取、取消和结果写入。
3. 结果按 TTL 过期；内存数据不会跨进程共享或重启保留。
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from threading import RLock

from src.customer_service.concurrency.tasks import (
    TERMINAL_TASK_STATUSES,
    ChatTask,
    TaskResult,
    TaskStatus,
)


@dataclass(frozen=True)
class _StoredResult:
    """保存结果及其过期时间。"""

    result: TaskResult
    expires_at: float


class InMemoryTaskStore:
    """仅在本进程内保存任务和结果的存储。"""

    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        self.clock = clock or time.time
        self._tasks: dict[tuple[str, str], ChatTask] = {}
        self._results: dict[tuple[str, str], _StoredResult] = {}
        self._lock = RLock()

    def save_task(self, task: ChatTask) -> ChatTask:
        """保存新任务。"""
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
        """更新任务状态；任务不存在时返回 None。"""
        key = (tenant_id, task_id)
        with self._lock:
            task = self._tasks.get(key)
            if task is None:
                return None
            # 所有终态都不可被迟到的工作线程覆盖。
            if task.status in TERMINAL_TASK_STATUSES:
                return task
            updated = task.with_status(status, error=error)
            self._tasks[key] = updated
            return updated

    def get_task(self, *, tenant_id: str, task_id: str) -> ChatTask | None:
        """按租户和任务 ID 查询任务。"""
        return self._tasks.get((tenant_id, task_id))

    def claim_task(self, *, tenant_id: str, task_id: str) -> bool:
        """仅允许一个消费者将排队任务切换为执行中。"""
        with self._lock:
            key = (tenant_id, task_id)
            task = self._tasks.get(key)
            if task is None or task.status != TaskStatus.QUEUED:
                return False
            self._tasks[key] = task.with_status(TaskStatus.RUNNING)
            return True

    def save_result(
        self,
        *,
        tenant_id: str,
        task_id: str,
        result: TaskResult,
        ttl_seconds: int,
    ) -> TaskResult | None:
        """保存结果并将尚未结束的任务标记为成功。"""
        key = (tenant_id, task_id)
        with self._lock:
            task = self._tasks.get(key)
            if task is None or task.status in TERMINAL_TASK_STATUSES:
                return None
            self._results[key] = _StoredResult(result=result, expires_at=self.clock() + ttl_seconds)
            self._tasks[key] = task.with_status(TaskStatus.SUCCEEDED)
            return result

    def get_result(self, *, tenant_id: str, task_id: str) -> TaskResult | None:
        """按租户和任务 ID 查询未过期结果。"""
        key = (tenant_id, task_id)
        stored = self._results.get(key)
        if stored is None:
            return None
        if stored.expires_at <= self.clock():
            self._results.pop(key, None)
            return None
        return stored.result
