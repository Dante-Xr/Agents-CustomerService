"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M9 - RQ 适配可行性预留
功能变化：
1. 新增队列 port 协议学习镜像。
2. 解释为什么先抽象接口，而不是立即替换为 RQ。
3. 明确 RQTaskQueueAdapterPlaceholder 只是占位符。
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from src.customer_service.concurrency.queue import QueueDecision
from src.customer_service.concurrency.tasks import ChatTask


@runtime_checkable
class TaskQueuePort(Protocol):
    """
    任务队列端口协议，供未来 RQ/Celery adapter 复用。

    学习说明：
    Protocol 定义“业务层需要什么能力”，而不是绑定某个具体队列框架。
    当前 InMemoryTaskQueue 和 RedisTaskQueue 已经拥有这些方法，所以它们天然满足协议。

    未来如果接 RQ，只要 RQ adapter 实现同样方法，API/worker 的调用方式就可以保持稳定。
    """

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
    ) -> QueueDecision:
        """将聊天请求加入队列。"""

    def dequeue(self) -> ChatTask | None:
        """取出一个待处理任务。"""

    def requeue_front(self, task: ChatTask) -> None:
        """将任务重新放回队首。"""

    def queue_length(self) -> int:
        """返回等待队列长度。"""


class RQTaskQueueAdapterPlaceholder:
    """
    RQ 队列 adapter 占位符，本阶段不提供运行实现。

    学习说明：
    这里故意抛 NotImplementedError，防止开发者误以为 RQ 已经可用。
    v0.2.4 的目标是保留迁移边界，不替换默认 Redis queue。
    """

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
    ) -> QueueDecision:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")

    def dequeue(self) -> ChatTask | None:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")

    def requeue_front(self, task: ChatTask) -> None:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")

    def queue_length(self) -> int:
        raise NotImplementedError("RQ adapter is not implemented in v0.2.4")
