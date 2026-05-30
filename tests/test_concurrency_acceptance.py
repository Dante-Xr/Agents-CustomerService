"""
?????2026-05-31
????v0.2.0
??????? 25 - ?????????
?????
1. ???????????
2. ????????????
3. ?? worker ? LLM ????????????
"""

from pathlib import Path

from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
from src.customer_service.concurrency.queue import InMemoryTaskQueue, QueueStatus
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import TaskStatus
from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
from src.customer_service.service.customer_agent import CustomerAgent


class EchoLLM:
    """??? LLM????????"""

    def invoke(self, messages):
        """???? LLM ???"""
        return "ok"


def test_can_simulate_large_enqueue_batch_without_llm_calls() -> None:
    """???????????????????? 100000 RPS ???"""
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=1200,
        max_tenant_queue_size=1200,
    )

    for index in range(1000):
        decision = queue.enqueue(
            tenant_id="tenant-a",
            message=f"message-{index}",
            context={},
            idempotency_key=f"tenant-a:message-{index}:zh-CN",
        )
        assert decision.status == QueueStatus.ACCEPTED

    assert queue.queue_length() == 1000


def test_queue_full_rejects_extra_requests() -> None:
    """??????????????????"""
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=2,
        max_tenant_queue_size=2,
    )

    assert queue.enqueue(tenant_id="tenant-a", message="m1", context={}, idempotency_key="1").status
    assert queue.enqueue(tenant_id="tenant-a", message="m2", context={}, idempotency_key="2").status
    rejected = queue.enqueue(tenant_id="tenant-a", message="m3", context={}, idempotency_key="3")

    assert rejected.status == QueueStatus.REJECTED
    assert rejected.reason == "global queue is full"


def test_worker_is_controlled_by_llm_concurrency_tokens() -> None:
    """LLM ??????worker ?????????????? queued?"""
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
    )
    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=1,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=30,
        clock=lambda: 100.0,
    )
    limiter.acquire_llm(tenant_id="tenant-a", token_id="external-task")
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=EchoLLM()),
        result_ttl_seconds=60,
        limiter=limiter,
    )

    assert worker.run_once() == WorkerRunResult.RATE_LIMITED
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.QUEUED
    assert queue.queue_length() == 1



def test_load_simulation_script_documents_scope() -> None:
    """???????????????? 100000 RPS ???"""
    script = Path("scripts/load/local_queue_simulation.py")

    assert script.exists()
    content = script.read_text(encoding="utf-8")
    assert "???? 100000 RPS ??" in content
    assert "InMemoryTaskQueue" in content
