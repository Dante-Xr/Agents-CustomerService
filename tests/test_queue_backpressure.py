"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 18 - 增加队列服务和背压策略
功能变化：
1. 新增队列未满时返回 task_id 的测试。
2. 新增全局队列满和单租户队列满的背压测试。
3. 新增相同幂等请求返回同一 task_id 的测试。
"""

from src.customer_service.concurrency.queue import InMemoryTaskQueue, QueueDecision, QueueStatus
from src.customer_service.concurrency.task_store import InMemoryTaskStore


def test_queue_accepts_task_when_capacity_is_available() -> None:
    """队列容量充足时应接受任务并返回 task_id。"""
    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(),
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )

    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="需要 LLM 回复",
        context={},
        idempotency_key="req-1",
    )

    assert decision.status == QueueStatus.ACCEPTED
    assert decision.task_id is not None
    assert decision.queue_position == 1


def test_queue_rejects_when_global_capacity_is_full() -> None:
    """全局队列满时应返回 rejected，不再创建新任务。"""
    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(),
        max_global_queue_size=1,
        max_tenant_queue_size=5,
    )
    queue.enqueue(tenant_id="tenant-a", message="first", context={}, idempotency_key="req-1")

    decision = queue.enqueue(
        tenant_id="tenant-b",
        message="second",
        context={},
        idempotency_key="req-2",
    )

    assert decision == QueueDecision.rejected(reason="global queue is full", retry_after_seconds=2)


def test_queue_rejects_only_the_tenant_that_exceeds_capacity() -> None:
    """单租户队列满时只拒绝该租户，不影响其他租户。"""
    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(),
        max_global_queue_size=10,
        max_tenant_queue_size=1,
    )
    queue.enqueue(tenant_id="tenant-a", message="first", context={}, idempotency_key="req-1")

    rejected = queue.enqueue(
        tenant_id="tenant-a",
        message="second",
        context={},
        idempotency_key="req-2",
    )
    accepted = queue.enqueue(
        tenant_id="tenant-b",
        message="third",
        context={},
        idempotency_key="req-3",
    )

    assert rejected == QueueDecision.rejected(reason="tenant queue is full", retry_after_seconds=2)
    assert accepted.status == QueueStatus.ACCEPTED


def test_queue_returns_same_task_for_same_idempotency_key() -> None:
    """相同幂等键重复入队时应返回同一个 task_id。"""
    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(),
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )

    first = queue.enqueue(
        tenant_id="tenant-a",
        message="hello",
        context={},
        idempotency_key="same-request",
    )
    second = queue.enqueue(
        tenant_id="tenant-a",
        message="hello again",
        context={},
        idempotency_key="same-request",
    )

    assert first.status == QueueStatus.ACCEPTED
    assert second.status == QueueStatus.ACCEPTED
    assert second.task_id == first.task_id
