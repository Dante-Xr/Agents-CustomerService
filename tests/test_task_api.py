"""
?????2026-05-31
????v0.2.0
??????? 22 - ??????????????
?????
1. ?????????????
2. ???????????
3. ???????????
4. ??? tenant ???????
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.customer_service.api.metrics import build_metrics_router
from src.customer_service.api.tasks import build_tasks_router
from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import TaskResult, TaskStatus


def _build_client() -> tuple[
    TestClient,
    InMemoryTaskQueue,
    InMemoryTaskStore,
    InMemoryConcurrencyLimiter,
]:
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=10,
        max_tenant_llm_concurrency=2,
        token_ttl_seconds=30,
        clock=lambda: 100.0,
    )
    app = FastAPI()
    app.include_router(build_tasks_router(store=store))
    app.include_router(build_metrics_router(queue=queue, limiter=limiter))
    return TestClient(app), queue, store, limiter


def test_get_task_returns_status_and_result() -> None:
    """GET /v1/tasks/{task_id} ???????????"""
    client, queue, store, _ = _build_client()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    store.save_result(
        tenant_id="tenant-a",
        task_id=decision.task_id,
        result=TaskResult(
            answer="done",
            llm_used=True,
            answer_mode="llm",
        ),
        ttl_seconds=60,
    )

    response = client.get(f"/v1/tasks/{decision.task_id}", params={"tenant_id": "tenant-a"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["task_id"] == decision.task_id
    assert payload["data"]["status"] == "succeeded"
    assert payload["data"]["result"]["answer"] == "done"


def test_get_task_does_not_allow_cross_tenant_lookup() -> None:
    """???? tenant ?????"""
    client, queue, _, _ = _build_client()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )

    response = client.get(f"/v1/tasks/{decision.task_id}", params={"tenant_id": "tenant-b"})

    assert response.status_code == 404


def test_cancel_unfinished_task_marks_cancelled() -> None:
    """POST /v1/tasks/{task_id}/cancel ?????????"""
    client, queue, store, _ = _build_client()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )

    response = client.post(f"/v1/tasks/{decision.task_id}/cancel", params={"tenant_id": "tenant-a"})

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "cancelled"
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.CANCELLED


def test_metrics_concurrency_returns_queue_and_limiter_snapshot() -> None:
    """GET /v1/metrics/concurrency ???????????"""
    client, queue, _, limiter = _build_client()
    queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1")

    response = client.get("/v1/metrics/concurrency")

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["queue_length"] == 1
    assert payload["data"]["global_llm_in_use"] == 1
    assert payload["data"]["tenant_llm_in_use"] == {"tenant-a": 1}
