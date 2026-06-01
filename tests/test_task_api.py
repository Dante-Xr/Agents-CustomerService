"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 综合测试适配
功能变化：
1. 任务状态查询 API 测试。
2. 任务取消 API 测试。
3. 并发度指标 API 测试。
4. 跨租户访问拒绝测试。
5. v0.2.2: 适配认证基线，测试携带 Bearer Token。
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.customer_service.api.metrics import build_metrics_router
from src.customer_service.api.tasks import build_tasks_router
from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import TaskResult, TaskStatus

# v0.2.2: 测试用认证 token
AUTH_HEADERS = {"Authorization": "Bearer test-token"}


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
    # v0.2.2: 设置认证配置到 app.state
    app.state.service_token = "test-token"
    app.state.hmac_secret = "test-secret"
    app.include_router(build_tasks_router(store=store))
    app.include_router(build_metrics_router(queue=queue, limiter=limiter))
    return TestClient(app), queue, store, limiter


def test_get_task_returns_status_and_result() -> None:
    """GET /v1/tasks/{task_id} 应返回任务状态和结果。"""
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

    response = client.get(
        f"/v1/tasks/{decision.task_id}",
        params={"tenant_id": "tenant-a"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["task_id"] == decision.task_id
    assert payload["data"]["status"] == "succeeded"
    assert payload["data"]["result"]["answer"] == "done"


def test_get_task_does_not_allow_cross_tenant_lookup() -> None:
    """不应允许跨租户查询任务。"""
    client, queue, _, _ = _build_client()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )

    response = client.get(
        f"/v1/tasks/{decision.task_id}",
        params={"tenant_id": "tenant-b"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 404


def test_cancel_unfinished_task_marks_cancelled() -> None:
    """POST /v1/tasks/{task_id}/cancel 应将未完成任务标记为 cancelled。"""
    client, queue, store, _ = _build_client()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )

    response = client.post(
        f"/v1/tasks/{decision.task_id}/cancel",
        params={"tenant_id": "tenant-a"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "cancelled"
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.CANCELLED


def test_metrics_concurrency_returns_queue_and_limiter_snapshot() -> None:
    """GET /v1/metrics/concurrency 应返回队列和并发度快照。"""
    client, queue, _, limiter = _build_client()
    queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1")

    response = client.get("/v1/metrics/concurrency", headers=AUTH_HEADERS)

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["queue_length"] == 1
    assert payload["data"]["global_llm_in_use"] == 1
    assert payload["data"]["tenant_llm_in_use"] == {"tenant-a": 1}
