"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M9 - RQ 适配可行性预留
功能变化：
1. 测试队列 port 协议。
2. 确认现有 InMemoryTaskQueue 可作为 TaskQueuePort 使用。
3. 确认 RQ adapter 当前只是占位，不替换默认队列。
"""

import pytest

from src.customer_service.concurrency.ports import (
    RQTaskQueueAdapterPlaceholder,
    TaskQueuePort,
)
from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore


def test_in_memory_task_queue_satisfies_task_queue_port() -> None:
    """v0.2.4: 当前队列实现应满足未来 adapter 共用的 port 协议。"""
    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(),
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )

    assert isinstance(queue, TaskQueuePort)


def test_rq_task_queue_adapter_placeholder_is_explicitly_not_enabled() -> None:
    """v0.2.4: RQ 仅为后续预留，本阶段不应静默启用。"""
    adapter = RQTaskQueueAdapterPlaceholder()

    with pytest.raises(NotImplementedError, match="RQ adapter is not implemented"):
        adapter.enqueue(
            tenant_id="tenant-a",
            message="hello",
            context={},
            idempotency_key="idem-1",
        )
