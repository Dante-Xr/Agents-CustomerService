"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M9 - RQ 适配可行性预留
功能变化：
1. 新增 TaskQueuePort 协议，抽象队列入队、出队、重排和长度接口。
2. 新增 RQTaskQueueAdapterPlaceholder，明确 RQ 本阶段不启用。
3. 保持默认队列仍为现有 InMemoryTaskQueue / RedisTaskQueue。
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from src.customer_service.concurrency.queue import QueueDecision
from src.customer_service.concurrency.tasks import ChatTask


@runtime_checkable
class TaskQueuePort(Protocol):
    """任务队列端口协议，供未来 RQ/Celery adapter 复用。"""

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str | None = None,
    ) -> QueueDecision:
        """将聊天请求加入队列。"""

    def dequeue(self) -> ChatTask | None:
        """取出一个待处理任务。"""

    def reserve_direct(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str,
        direct_reply: dict[str, Any],
    ) -> QueueDecision:
        """登记可重试的规则直答。"""

    def requeue_front(self, task: ChatTask) -> None:
        """将任务重新放回队首。"""

    def queue_length(self) -> int:
        """返回等待队列长度。"""


class RQTaskQueueAdapterPlaceholder:
    """RQ 队列 adapter 占位符，本阶段不提供运行实现。"""

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str | None = None,
    ) -> QueueDecision:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")

    def dequeue(self) -> ChatTask | None:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")

    def reserve_direct(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str,
        direct_reply: dict[str, Any],
    ) -> QueueDecision:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")

    def requeue_front(self, task: ChatTask) -> None:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")

    def queue_length(self) -> int:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")
