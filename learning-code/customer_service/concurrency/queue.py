"""
?????2026-05-31
????v0.2.0
??????? 18 - ?????????????? 20 - ?? worker ????
?????
1. ?? QueueStatus ? QueueDecision??????????
2. ?? InMemoryTaskQueue????????????????????
3. ?? dequeue?? worker ?? queued ???
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import ChatTask


class QueueStatus(StrEnum):
    """???????"""

    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class QueueDecision:
    """???????"""

    status: QueueStatus
    task_id: str | None = None
    queue_position: int | None = None
    reason: str | None = None
    retry_after_seconds: int | None = None

    @classmethod
    def accepted(cls, *, task_id: str, queue_position: int) -> QueueDecision:
        """?????????"""
        return cls(
            status=QueueStatus.ACCEPTED,
            task_id=task_id,
            queue_position=queue_position,
        )

    @classmethod
    def rejected(cls, *, reason: str, retry_after_seconds: int) -> QueueDecision:
        """?????????"""
        return cls(
            status=QueueStatus.REJECTED,
            reason=reason,
            retry_after_seconds=retry_after_seconds,
        )


class InMemoryTaskQueue:
    """???????????????????"""

    def __init__(
        self,
        *,
        store: InMemoryTaskStore,
        max_global_queue_size: int,
        max_tenant_queue_size: int,
        retry_after_seconds: int = 2,
    ) -> None:
        self.store = store
        self.max_global_queue_size = max_global_queue_size
        self.max_tenant_queue_size = max_tenant_queue_size
        self.retry_after_seconds = retry_after_seconds
        self._queue: list[tuple[str, str]] = []
        self._idempotency: dict[tuple[str, str], str] = {}

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
    ) -> QueueDecision:
        """????????????????????"""
        idempotency = (tenant_id, idempotency_key)
        existing_task_id = self._idempotency.get(idempotency)
        if existing_task_id is not None:
            return QueueDecision.accepted(
                task_id=existing_task_id,
                queue_position=self._queue_position(existing_task_id),
            )

        if len(self._queue) >= self.max_global_queue_size:
            return QueueDecision.rejected(
                reason="global queue is full",
                retry_after_seconds=self.retry_after_seconds,
            )

        if self._tenant_queue_size(tenant_id) >= self.max_tenant_queue_size:
            return QueueDecision.rejected(
                reason="tenant queue is full",
                retry_after_seconds=self.retry_after_seconds,
            )

        task = ChatTask.create(tenant_id=tenant_id, message=message, context=context)
        self.store.save_task(task)
        self._queue.append((tenant_id, task.id))
        self._idempotency[idempotency] = task.id
        return QueueDecision.accepted(task_id=task.id, queue_position=len(self._queue))

    def dequeue(self) -> ChatTask | None:
        """? FIFO ?????? queued ?????????? None?"""
        if not self._queue:
            return None
        tenant_id, task_id = self._queue.pop(0)
        return self.store.get_task(tenant_id=tenant_id, task_id=task_id)

    def requeue_front(self, task: ChatTask) -> None:
        """????????? worker ??????????"""
        self._queue.insert(0, (task.tenant_id, task.id))

    def queue_length(self) -> int:
        """??????????????????"""
        return len(self._queue)

    def _tenant_queue_size(self, tenant_id: str) -> int:
        return sum(1 for queued_tenant_id, _ in self._queue if queued_tenant_id == tenant_id)

    def _queue_position(self, task_id: str) -> int:
        for index, (_, queued_task_id) in enumerate(self._queue, start=1):
            if queued_task_id == task_id:
                return index
        return len(self._queue)
# 学习说明：v0.2.0 高并发结构
# 这个学习镜像文件用于理解运行版代码，不作为生产部署来源。
# async 表示 API 入口尽快返回；Redis 用于队列、状态、限流和结果共享。
# 队列用于削峰和背压；worker 用于执行 LLM 慢任务；限流用于保护全局和租户级并发。
# 调试建议：先跑对应 pytest，再看任务状态、队列长度、Redis 健康状态和 limiter snapshot。
