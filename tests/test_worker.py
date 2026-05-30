"""
?????2026-05-31
????v0.2.0
??????? 20 - ?? worker ????
?????
1. ?? worker ?? queued ??????
2. ?? worker ???? result ????
3. ?? worker ??????????
"""

from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import TaskStatus
from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
from src.customer_service.service.customer_agent import CustomerAgent


class EchoLLM:
    """??? LLM????????"""

    def invoke(self, messages):
        """???? LLM ???"""
        return "worker llm answer"


class TimeoutLLM:
    """????? LLM?"""

    def invoke(self, messages):
        """?? LLM ???"""
        raise TimeoutError("llm timeout")


class FailingLLM:
    """????? LLM?"""

    def invoke(self, messages):
        """??????????????"""
        raise RuntimeError("provider failed with api_key=sk-secret")


def _build_queue_and_store() -> tuple[InMemoryTaskQueue, InMemoryTaskStore]:
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    return queue, store


def test_worker_claims_queued_task_and_writes_success_result() -> None:
    """worker ??? queued ?????????? succeeded ? result?"""
    queue, store = _build_queue_and_store()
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
    )

    run_result = worker.run_once()

    assert run_result == WorkerRunResult.PROCESSED
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.SUCCEEDED
    result = store.get_result(tenant_id="tenant-a", task_id=decision.task_id)
    assert result is not None
    assert result.answer == "worker llm answer"
    assert result.llm_used is True
    assert result.answer_mode == "llm"


def test_worker_returns_idle_when_no_task_is_available() -> None:
    """????? worker ??? idle???????"""
    queue, store = _build_queue_and_store()
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=EchoLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.IDLE


def test_worker_marks_timeout_without_result() -> None:
    """LLM ??? worker ??? timeout?????? result?"""
    queue, store = _build_queue_and_store()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=TimeoutLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.TIMEOUT
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.TIMEOUT
    assert task.error == "llm timeout"
    assert store.get_result(tenant_id="tenant-a", task_id=decision.task_id) is None


def test_worker_marks_failed_without_sensitive_error_detail() -> None:
    """????? worker ??? failed?????????????"""
    queue, store = _build_queue_and_store()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=FailingLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.FAILED
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.FAILED
    assert task.error == "worker execution failed"
    assert "sk-secret" not in task.error
    assert "provider failed" not in task.error
