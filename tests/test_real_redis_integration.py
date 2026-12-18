"""
开发日期：2026-06-01
版本号：v0.2.1
关联任务：v0.2.1 - 真实 Redis 集成测试
功能变化：
1. 新增真实 Redis server 可用时的队列、状态存储和限流集成测试。
2. Redis 不可用时自动跳过，不阻塞非 Docker 本机开发。
3. 测试使用独立 namespace，并在结束时清理测试 key。
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pytest

from src.customer_service.concurrency.limiters import RedisConcurrencyLimiter
from src.customer_service.concurrency.queue import QueueStatus, RedisTaskQueue
from src.customer_service.concurrency.redis_store import RedisTaskStore
from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus


@dataclass(frozen=True)
class RealRedisContext:
    """真实 Redis 集成测试上下文。"""

    redis: object
    namespace: str


@pytest.mark.integration()
def test_real_redis_enforces_tenant_and_global_concurrency(
    real_redis_context: RealRedisContext,
) -> None:
    """真实 Redis 同时验证租户上限、全局上限和释放后的恢复。"""
    redis = real_redis_context.redis
    tenant_a = f"{real_redis_context.namespace}-a"
    tenant_b = f"{real_redis_context.namespace}-b"
    tenant_c = f"{real_redis_context.namespace}-c"
    limiter = RedisConcurrencyLimiter(
        redis=redis, max_global_llm_concurrency=2,
        max_tenant_llm_concurrency=1, token_ttl_seconds=60,
    )
    try:
        assert limiter.acquire_llm(tenant_id=tenant_a, token_id="one").allowed
        rejected = limiter.acquire_llm(tenant_id=tenant_a, token_id="two")
        assert rejected.reason == "tenant llm concurrency limit reached"
        assert limiter.acquire_llm(tenant_id=tenant_b, token_id="one").allowed
        rejected = limiter.acquire_llm(tenant_id=tenant_c, token_id="one")
        assert rejected.reason == "global llm concurrency limit reached"
        limiter.release_llm(tenant_id=tenant_a, token_id="one")
        assert limiter.acquire_llm(tenant_id=tenant_c, token_id="one").allowed
    finally:
        for tenant in (tenant_a, tenant_b, tenant_c):
            limiter.release_llm(tenant_id=tenant, token_id="one")


@pytest.mark.integration()
def test_real_redis_poll_hides_result_completed_after_status_read(
    real_redis_context: RealRedisContext, monkeypatch
) -> None:
    """真实 Redis 在状态快照后完成任务时，下次轮询才能读取结果。"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.customer_service.api.tasks import build_tasks_router

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=redis, store=store, max_global_queue_size=10, max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}", processing_queue_key=f"cs:processing:{namespace}",
    )
    decision = queue.enqueue(
        tenant_id=namespace, message="brand story", context={}, idempotency_key="poll-race"
    )
    original = store.get_task

    def complete_after_read(**kwargs):
        snapshot = original(**kwargs)
        store.save_result(
            **kwargs, result=TaskResult(answer="done", llm_used=True, answer_mode="llm"),
            ttl_seconds=60,
        )
        return snapshot

    app = FastAPI()
    app.state.service_token = "test-token"
    app.include_router(build_tasks_router(store=store))
    client = TestClient(app)
    monkeypatch.setattr(store, "get_task", complete_after_read)
    path = f"/v1/tasks/{decision.task_id}"
    kwargs = {"params": {"tenant_id": namespace}, "headers": {"Authorization": "Bearer test-token"}}
    first = client.get(path, **kwargs)
    assert first.status_code == 200
    assert first.json()["data"]["status"] == "queued"
    assert first.json()["data"]["result"] is None
    monkeypatch.setattr(store, "get_task", original)
    second = client.get(path, **kwargs)
    assert second.json()["data"]["status"] == "succeeded"
    assert second.json()["data"]["result"]["answer"] == "done"


@pytest.mark.integration()
def test_real_redis_worker_task_api_preserves_answer_metadata(
    real_redis_context: RealRedisContext,
) -> None:
    """真实 Redis 中的 Worker 结果经任务 API 返回时保留意图与知识来源。"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.customer_service.api.tasks import build_tasks_router
    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.knowledge.models import KnowledgeEntry
    from src.customer_service.service.customer_agent import CustomerAgent

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )
    entry = KnowledgeEntry(tenant_id=namespace, title="brand", content="知识答案")

    class Knowledge:
        def search(self, **kwargs):
            return [entry]

    decision = queue.enqueue(
        tenant_id=namespace, message="brand story", context={}, idempotency_key="answer-metadata"
    )
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(knowledge_service=Knowledge()),
        result_ttl_seconds=60,
    )
    assert worker.run_once() == WorkerRunResult.PROCESSED
    app = FastAPI()
    app.state.service_token = "test-token"
    app.include_router(build_tasks_router(store=store))
    response = TestClient(app).get(
        f"/v1/tasks/{decision.task_id}",
        params={"tenant_id": namespace},
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 200
    result = response.json()["data"]["result"]
    assert result["answer"] == "知识答案"
    assert result["answer_mode"] == "knowledge"
    assert result["intent"] == "llm_required"
    assert result["knowledge_sources"] == [entry.id]
    assert result["missing_fields"] == []


@pytest.mark.integration()
def test_real_redis_rejects_credentials_before_persisting_task(
    real_redis_context: RealRedisContext,
) -> None:
    """内部队列调用也不能将可识别的凭据写入 Redis。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )
    with pytest.raises(ValueError, match="credential data"):
        queue.enqueue(
            tenant_id=namespace,
            message="brand",
            context={"items": [{"apiKey": "secret"}]},
            idempotency_key="sensitive",
        )
    assert queue.queue_length() == 0
    assert list(redis.scan_iter(match=f"*{namespace}*")) == []


@pytest.mark.integration()
def test_real_redis_queue_recovers_after_unavailable_startup(
    real_redis_context: RealRedisContext, monkeypatch
) -> None:
    """启动健康检查失败后，Redis 恢复即可在原应用上真实入队并查询。"""
    import json

    from fastapi.testclient import TestClient

    from src.customer_service.core.config import AppConfig, ConcurrencyConfig, RedisConfig
    from src.customer_service.main import create_app

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    real_ping = redis.ping
    unavailable = True

    def ping():
        if unavailable:
            raise ConnectionError("startup unavailable")
        return real_ping()

    monkeypatch.setattr(redis, "ping", ping)
    config = AppConfig(
        redis=RedisConfig(url="redis://127.0.0.1:6379/0"),
        concurrency=ConcurrencyConfig(mode="redis_queue"),
        service_token="test-token",
        hmac_secret="test-secret",
    )
    client = TestClient(create_app(config=config, redis=redis))
    headers = {"Authorization": "Bearer test-token"}
    body = {"tenant_id": namespace, "message": "brand story", "context": {}}
    assert client.post("/v1/chat", json=body, headers=headers).status_code == 503
    unavailable = False
    task_id = None
    try:
        response = client.post("/v1/chat", json=body, headers=headers)
        assert response.status_code == 200
        assert response.json()["data"]["answer_mode"] == "queued"
        task_id = response.json()["data"]["task_id"]
        result = client.get(
            f"/v1/tasks/{task_id}", params={"tenant_id": namespace}, headers=headers
        )
        assert result.json()["data"]["status"] == "queued"
    finally:
        if task_id:
            item = json.dumps({"tenant_id": namespace, "task_id": task_id}, ensure_ascii=False)
            redis.lrem("cs:queue:default", 0, item)


@pytest.mark.integration()
def test_real_redis_preserves_task_locale_and_business_context(
    real_redis_context: RealRedisContext,
) -> None:
    """真实 Redis 往返及状态变化不能覆盖业务上下文中的 locale。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )
    decision = queue.enqueue(
        tenant_id=namespace,
        message="brand",
        context={"locale": "business-value"},
        locale="en-US",
        idempotency_key="locale",
    )
    task = store.update_task_status(
        tenant_id=namespace, task_id=decision.task_id, status=TaskStatus.RUNNING
    )
    assert task.locale == "en-US"
    assert task.context == {"locale": "business-value"}
    assert store.get_task(tenant_id=namespace, task_id=decision.task_id).locale == "en-US"


@pytest.mark.integration()
@pytest.mark.parametrize("terminal", [TaskStatus.FAILED, TaskStatus.TIMEOUT, TaskStatus.REJECTED])
def test_real_redis_terminal_state_rejects_late_result_and_retry(
    real_redis_context: RealRedisContext,
    terminal: TaskStatus,
) -> None:
    """真实 Redis 的失败终态不能被迟到结果或持租失败回调覆盖。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )
    decision = queue.enqueue(
        tenant_id=namespace, message="test", context={}, idempotency_key="terminal"
    )
    task = queue.dequeue()
    assert queue.claim_task(task)
    store.update_task_status(tenant_id=namespace, task_id=decision.task_id, status=terminal)
    store.update_task_status(
        tenant_id=namespace, task_id=decision.task_id, status=TaskStatus.RUNNING
    )
    saved = queue.save_result(task, TaskResult(answer="late", llm_used=True, answer_mode="llm"), 60)
    assert saved is False
    assert queue.fail_task(task, TaskStatus.FAILED, "late error") == terminal.value
    assert store.get_task(tenant_id=namespace, task_id=decision.task_id).status == terminal
    assert store.get_result(tenant_id=namespace, task_id=decision.task_id) is None
    assert queue.queue_length() == 0
    assert redis.llen(queue.processing_queue_key) == 0


@pytest.mark.integration()
def test_real_redis_cancelled_task_discards_late_result(
    real_redis_context: RealRedisContext,
) -> None:
    """Redis 中取消后的迟到结果不得重新激活任务。"""
    store = RedisTaskStore(redis=real_redis_context.redis, task_ttl_seconds=60)
    task = ChatTask.create(tenant_id=real_redis_context.namespace, message="test", context={})
    store.save_task(task)
    store.update_task_status(tenant_id=task.tenant_id, task_id=task.id, status=TaskStatus.CANCELLED)
    store.update_task_status(tenant_id=task.tenant_id, task_id=task.id, status=TaskStatus.RUNNING)
    store.save_result(
        tenant_id=task.tenant_id,
        task_id=task.id,
        result=TaskResult(answer="late", llm_used=True, answer_mode="llm"),
        ttl_seconds=60,
    )
    assert store.get_task(tenant_id=task.tenant_id, task_id=task.id).status == TaskStatus.CANCELLED
    assert store.get_result(tenant_id=task.tenant_id, task_id=task.id) is None


@pytest.mark.integration()
def test_real_redis_cancel_and_completion_have_one_winner(
    real_redis_context: RealRedisContext,
) -> None:
    """真实 Redis 并发取消与完成时，最终状态和结果必须一致。"""
    from threading import Barrier

    store = RedisTaskStore(redis=real_redis_context.redis, task_ttl_seconds=60)
    for _ in range(30):
        task = ChatTask.create(tenant_id=real_redis_context.namespace, message="test", context={})
        store.save_task(task)
        store.update_task_status(
            tenant_id=task.tenant_id, task_id=task.id, status=TaskStatus.RUNNING
        )
        gate = Barrier(2)

        def cancel(gate=gate, task=task):
            gate.wait()
            return store.update_task_status(
                tenant_id=task.tenant_id, task_id=task.id, status=TaskStatus.CANCELLED
            )

        def complete(gate=gate, task=task):
            gate.wait()
            return store.save_result(
                tenant_id=task.tenant_id,
                task_id=task.id,
                result=TaskResult(answer="ok", llm_used=True, answer_mode="llm"),
                ttl_seconds=60,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            cancelled = executor.submit(cancel)
            completed = executor.submit(complete)
            cancelled.result()
            completed.result()
        current = store.get_task(tenant_id=task.tenant_id, task_id=task.id)
        result = store.get_result(tenant_id=task.tenant_id, task_id=task.id)
        assert (current.status == TaskStatus.CANCELLED and result is None) or (
            current.status == TaskStatus.SUCCEEDED and result is not None
        )


@pytest.mark.integration()
def test_real_redis_parallel_enqueue_reuses_single_task(
    real_redis_context: RealRedisContext,
) -> None:
    """多个客户端重试同一消息时，Redis 原子入队只建立一个任务。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=20,
        max_tenant_queue_size=20,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )

    def enqueue(_):
        return queue.enqueue(
            tenant_id=namespace, message="same", context={}, idempotency_key=f"same-{namespace}"
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        decisions = list(executor.map(enqueue, range(20)))
    assert len({item.task_id for item in decisions}) == 1
    assert queue.queue_length() == 1


@pytest.mark.integration()
def test_real_redis_direct_and_queue_compete_for_one_message(
    real_redis_context: RealRedisContext,
) -> None:
    """规则直答和排队并发竞争时，双方必须复用同一结果。"""
    from threading import Barrier

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    kwargs = dict(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )
    direct_queue, queued_queue = RedisTaskQueue(**kwargs), RedisTaskQueue(**kwargs)
    common = dict(
        tenant_id=namespace,
        message="same",
        context={},
        locale="en-US",
        idempotency_key="direct-race",
    )
    gate = Barrier(2)

    def direct():
        gate.wait()
        return direct_queue.reserve_direct(**common, direct_reply={"answer": "rule"})

    def queued():
        gate.wait()
        return queued_queue.enqueue(**common)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(direct), executor.submit(queued)]
        first, second = (future.result(timeout=5) for future in futures)
    assert first.status == second.status == QueueStatus.ACCEPTED
    assert first.task_id == second.task_id
    assert first.direct_reply == second.direct_reply
    assert queued_queue.queue_length() == (0 if first.direct_reply else 1)
    retry = RedisTaskQueue(**kwargs).reserve_direct(**common, direct_reply={"answer": "changed"})
    assert retry.task_id == first.task_id
    assert retry.direct_reply == first.direct_reply


@pytest.mark.integration()
def test_real_redis_concurrent_conflicting_payloads_create_one_task(
    real_redis_context: RealRedisContext,
) -> None:
    """相同消息标识并发提交不同载荷时，只能创建一个任务。"""
    from threading import Barrier

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )
    gate = Barrier(2)

    def submit(order_id):
        gate.wait()
        return queue.enqueue(
            tenant_id=namespace,
            message="brand story",
            context={"order_id": order_id},
            locale="en-US",
            idempotency_key="same-message",
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        decisions = list(executor.map(submit, ["order-1", "order-2"]))
    assert sorted(item.status.value for item in decisions) == ["accepted", "conflict"]
    assert queue.queue_length() == 1


@pytest.mark.integration()
def test_real_redis_retry_after_status_change_preserves_context(
    real_redis_context: RealRedisContext,
) -> None:
    """状态更新后，同一载荷的空数组和嵌套结构仍应保持原样并可去重。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )
    payload = dict(
        tenant_id=namespace,
        message="brand",
        context={"items": [], "details": {"a": []}},
        locale="en-US",
        idempotency_key="status-change",
    )
    first = queue.enqueue(**payload)
    assert store.claim_task(tenant_id=namespace, task_id=first.task_id)
    retry = queue.enqueue(**payload)
    assert retry.status == QueueStatus.ACCEPTED
    assert retry.task_id == first.task_id
    task = store.get_task(tenant_id=namespace, task_id=first.task_id)
    assert task.context == payload["context"]


@pytest.mark.integration()
def test_real_redis_parallel_claim_allows_only_one_worker(
    real_redis_context: RealRedisContext,
) -> None:
    """多个消费者同时领取时只能有一个成功。"""
    store = RedisTaskStore(redis=real_redis_context.redis, task_ttl_seconds=60)
    task = ChatTask.create(tenant_id=real_redis_context.namespace, message="test", context={})
    store.save_task(task)
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(
                lambda _: store.claim_task(tenant_id=task.tenant_id, task_id=task.id), range(20)
            )
        )
    assert results.count(True) == 1


@pytest.mark.integration()
def test_real_redis_idempotency_ttl_does_not_exceed_task_ttl(
    real_redis_context: RealRedisContext,
) -> None:
    """原子入队的去重映射不得晚于任务过期。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=20)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
        queue_key=f"cs:queue:{namespace}",
    )
    decision = queue.enqueue(
        tenant_id=namespace, message="test", context={}, idempotency_key="ttl-test"
    )
    assert decision.status == QueueStatus.ACCEPTED
    assert 0 < redis.ttl(queue._idempotency_key(namespace, "ttl-test")) <= 20


@pytest.mark.integration()
def test_real_redis_recovery_respects_lease_and_fences_old_worker(
    real_redis_context: RealRedisContext,
) -> None:
    """活跃任务不被恢复；租约失效后旧 Worker 不能写入或确认新任务。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    kwargs = dict(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
        dead_letter_key=f"cs:dead:{namespace}",
        lease_seconds=30,
    )
    first_queue = RedisTaskQueue(**kwargs)
    second_queue = RedisTaskQueue(**kwargs)
    decision = first_queue.enqueue(
        tenant_id=namespace, message="test", context={}, idempotency_key="lease-test"
    )
    first = first_queue.dequeue()
    assert first.id == decision.task_id
    assert first_queue.claim_task(first)
    assert (
        store.save_result(
            tenant_id=namespace,
            task_id=first.id,
            result=TaskResult(answer="unfenced", llm_used=True, answer_mode="llm"),
            ttl_seconds=60,
        )
        is None
    )
    assert second_queue.recover_processing_tasks() == 0
    redis.delete(first_queue.lease_key(first))
    assert second_queue.recover_processing_tasks() == 1
    second = second_queue.dequeue()
    assert second.id == first.id
    assert second_queue.claim_task(second)
    assert (
        first_queue.save_result(
            first, TaskResult(answer="stale", llm_used=True, answer_mode="llm"), 60
        )
        is False
    )
    assert first_queue.fail_task(first, TaskStatus.FAILED, "old failure") == "lost"
    first_queue.requeue_front(first)
    assert first_queue.queue_length() == 0
    first_queue.ack(first)
    assert redis.llen(second_queue.processing_queue_key) == 1
    assert (
        second_queue.save_result(
            second, TaskResult(answer="current", llm_used=True, answer_mode="llm"), 60
        )
        is True
    )
    second_queue.ack(second)
    assert store.get_result(tenant_id=namespace, task_id=first.id).answer == "current"
    assert redis.llen(second_queue.processing_queue_key) == 0


@pytest.mark.integration()
def test_real_redis_failure_retry_and_cancellation_do_not_revive_task(
    real_redis_context: RealRedisContext,
) -> None:
    """取消和持租失败处理竞争时不得重新激活已取消任务。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
        lease_seconds=30,
    )
    decision = queue.enqueue(
        tenant_id=namespace, message="test", context={}, idempotency_key="cancel-retry"
    )
    task = queue.dequeue()
    assert queue.claim_task(task)
    store.update_task_status(
        tenant_id=namespace, task_id=decision.task_id, status=TaskStatus.CANCELLED
    )
    assert queue.fail_task(task, TaskStatus.FAILED, "failure") == "cancelled"
    assert queue.queue_length() == 0
    assert redis.llen(queue.processing_queue_key) == 0
    assert (
        store.get_task(tenant_id=namespace, task_id=decision.task_id).status == TaskStatus.CANCELLED
    )


@pytest.mark.integration()
def test_real_redis_worker_renews_lease_during_long_model_call(
    real_redis_context: RealRedisContext,
) -> None:
    """活跃 Worker 的模型调用超过租期时仍不应被另一进程恢复。"""
    from threading import Event
    from time import sleep

    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.service.customer_agent import CustomerAgent

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    kwargs = dict(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
        dead_letter_key=f"cs:dead:{namespace}",
        lease_seconds=1,
    )
    queue = RedisTaskQueue(**kwargs)
    recovery = RedisTaskQueue(**kwargs)
    started = Event()
    release = Event()

    class SlowModel:
        def invoke(self, payload):
            started.set()
            assert release.wait(5)
            return "finished"

    decision = queue.enqueue(
        tenant_id=namespace, message="brand story", context={}, idempotency_key="renew-test"
    )
    worker = TaskWorker(
        queue=queue, store=store, agent=CustomerAgent(llm=SlowModel()), result_ttl_seconds=60
    )
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(worker.run_once)
        assert started.wait(3)
        sleep(1.5)
        assert recovery.recover_processing_tasks() == 0
        release.set()
        assert future.result(timeout=3) == WorkerRunResult.PROCESSED
    assert store.get_result(tenant_id=namespace, task_id=decision.task_id).answer == "finished"


@pytest.mark.integration()
def test_real_redis_worker_recovers_from_transient_lease_renewal_error(
    real_redis_context: RealRedisContext, monkeypatch, caplog
) -> None:
    """续约暂时失败后应重试，过了初始租期也不能重复恢复任务。"""
    import time
    from threading import Event

    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.service.customer_agent import CustomerAgent

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    kwargs = dict(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
        lease_seconds=3,
    )
    queue = RedisTaskQueue(**kwargs)
    recovery = RedisTaskQueue(**kwargs)
    original_renew = queue.renew_lease
    renewed = Event()
    started = Event()
    release = Event()
    attempts = 0

    def flaky_renew(task):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ConnectionError("sensitive connection detail")
        result = original_renew(task)
        if result:
            renewed.set()
        return result

    class SlowModel:
        def invoke(self, payload):
            started.set()
            assert release.wait(8)
            return "finished"

    monkeypatch.setattr(queue, "renew_lease", flaky_renew)
    decision = queue.enqueue(
        tenant_id=namespace, message="brand story", context={}, idempotency_key="renew-error"
    )
    worker = TaskWorker(
        queue=queue, store=store, agent=CustomerAgent(llm=SlowModel()), result_ttl_seconds=60
    )
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(worker.run_once)
        try:
            assert started.wait(3)
            assert renewed.wait(5)
            # 成功续约之后越过原始租期，再由另一消费者检查恢复条件。
            time.sleep(1.2)
            assert recovery.recover_processing_tasks() == 0
        finally:
            release.set()
        assert future.result(timeout=3) == WorkerRunResult.PROCESSED
    assert attempts >= 2
    assert "Task lease renewal failed; will retry" in caplog.text
    assert "sensitive connection detail" not in caplog.text
    assert store.get_result(tenant_id=namespace, task_id=decision.task_id).answer == "finished"


@pytest.mark.integration()
def test_real_redis_connection_break_and_reconnect_while_worker_runs(
    real_redis_context: RealRedisContext, caplog
) -> None:
    """真实断连后验证短暂恢复，以及长时间失联后旧结果被隔离。"""
    import select
    import socket
    import socketserver
    import time
    from threading import Event, Thread

    from redis import Redis
    from redis.backoff import NoBackoff
    from redis.retry import Retry

    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.service.customer_agent import CustomerAgent

    upstream_client = real_redis_context.redis
    upstream_address = upstream_client.connection_pool.connection_kwargs
    upstream_host = upstream_address["host"]
    upstream_port = upstream_address["port"]
    if (
        upstream_address.get("db", 0) != 0
        or upstream_address.get("username")
        or upstream_address.get("password")
    ):
        pytest.skip("TCP 故障测试只支持隔离 Redis 的无认证 0 号数据库")

    unavailable = Event()

    class ProxyHandler(socketserver.BaseRequestHandler):
        def handle(self):
            if unavailable.is_set():
                return
            try:
                with socket.create_connection((upstream_host, upstream_port), timeout=2) as target:
                    sockets = (self.request, target)
                    while not unavailable.is_set():
                        readable, _, _ = select.select(sockets, [], [], 0.05)
                        for source in readable:
                            data = source.recv(65536)
                            if not data:
                                return
                            destination = target if source is self.request else self.request
                            destination.sendall(data)
            except OSError:
                return

    class ProxyServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    proxy = ProxyServer(("127.0.0.1", 0), ProxyHandler)
    proxy_thread = Thread(target=proxy.serve_forever, daemon=True)
    proxy_thread.start()
    redis = Redis(
        host="127.0.0.1",
        port=proxy.server_address[1],
        socket_timeout=0.3,
        socket_connect_timeout=0.3,
        retry=Retry(NoBackoff(), 0),
    )
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    kwargs = dict(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
        lease_seconds=6,
    )
    queue = RedisTaskQueue(**kwargs)
    recovery = RedisTaskQueue(**kwargs)
    original_renew = queue.renew_lease
    failed = Event()
    renewed = Event()
    started = Event()
    release = Event()

    def observe_renew(task):
        try:
            result = original_renew(task)
        except Exception:
            failed.set()
            raise
        if result and failed.is_set():
            renewed.set()
        return result

    class SlowModel:
        def invoke(self, payload):
            started.set()
            assert release.wait(15)
            return "finished"

    queue.renew_lease = observe_renew
    try:
        decision = queue.enqueue(
            tenant_id=namespace, message="brand story", context={}, idempotency_key="tcp-outage"
        )
        worker = TaskWorker(
            queue=queue, store=store, agent=CustomerAgent(llm=SlowModel()), result_ttl_seconds=60
        )
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(worker.run_once)
            try:
                assert started.wait(3)
                unavailable.set()
                assert failed.wait(5)
                unavailable.clear()
                assert renewed.wait(5)
                assert recovery.recover_processing_tasks() == 0
            finally:
                unavailable.clear()
                release.set()
            assert future.result(timeout=3) == WorkerRunResult.PROCESSED
        assert "Task lease renewal failed; will retry" in caplog.text
        assert store.get_result(tenant_id=namespace, task_id=decision.task_id).answer == "finished"
        assert redis.llen(queue.processing_queue_key) == 0

        # 第二轮让旧 Worker 的连接持续中断至租约到期，由另一 Worker 接管。
        started, release, failed = Event(), Event(), Event()
        kwargs["lease_seconds"] = 2
        old_queue = RedisTaskQueue(**kwargs)
        original_renew = old_queue.renew_lease
        old_queue.renew_lease = observe_renew
        direct_store = RedisTaskStore(redis=upstream_client, task_ttl_seconds=120)
        direct_kwargs = {**kwargs, "redis": upstream_client, "store": direct_store}
        direct_queue = RedisTaskQueue(**direct_kwargs)
        second = old_queue.enqueue(
            tenant_id=namespace, message="brand story", context={}, idempotency_key="tcp-expiry"
        )
        old_worker = TaskWorker(
            queue=old_queue,
            store=store,
            agent=CustomerAgent(llm=SlowModel()),
            result_ttl_seconds=60,
        )

        class NewModel:
            def invoke(self, payload):
                return "new worker answer"

        new_worker = TaskWorker(
            queue=direct_queue,
            store=direct_store,
            agent=CustomerAgent(llm=NewModel()),
            result_ttl_seconds=60,
        )
        with ThreadPoolExecutor(max_workers=1) as executor:
            old_future = executor.submit(old_worker.run_once)
            try:
                assert started.wait(3)
                unavailable.set()
                assert failed.wait(4)
                deadline = time.monotonic() + 5
                recovered = 0
                while not recovered and time.monotonic() < deadline:
                    time.sleep(0.1)
                    recovered = direct_queue.recover_processing_tasks()
                assert recovered == 1
                assert new_worker.run_once() == WorkerRunResult.PROCESSED
            finally:
                unavailable.clear()
                release.set()
            assert old_future.result(timeout=5) == WorkerRunResult.CANCELLED
        assert direct_store.get_result(tenant_id=namespace, task_id=second.task_id).answer == (
            "new worker answer"
        )
        assert upstream_client.llen(direct_queue.processing_queue_key) == 0
    finally:
        unavailable.clear()
        redis.close()
        proxy.shutdown()
        proxy.server_close()
        proxy_thread.join(timeout=2)


@pytest.mark.integration()
def test_real_redis_competing_recoveries_requeue_only_once(
    real_redis_context: RealRedisContext,
) -> None:
    """租约失效后两个恢复者竞争，任务只重新入队一次。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    kwargs = dict(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
        lease_seconds=30,
    )
    first, second = RedisTaskQueue(**kwargs), RedisTaskQueue(**kwargs)
    first.enqueue(tenant_id=namespace, message="test", context={}, idempotency_key="recover-test")
    task = first.dequeue()
    assert first.claim_task(task)
    redis.delete(first.lease_key(task))
    with ThreadPoolExecutor(max_workers=2) as executor:
        recovered = list(executor.map(lambda q: q.recover_processing_tasks(), (first, second)))
    assert sum(recovered) == 1
    assert first.queue_length() == 1


@pytest.mark.integration()
def test_real_redis_old_worker_cannot_override_recovered_worker(
    real_redis_context: RealRedisContext,
) -> None:
    """旧 Worker 恢复执行时，其迟到回答不能覆盖新消费者的结果。"""
    from threading import Event

    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.service.customer_agent import CustomerAgent

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    kwargs = dict(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
        lease_seconds=30,
    )
    first_queue, second_queue = RedisTaskQueue(**kwargs), RedisTaskQueue(**kwargs)
    started, release = Event(), Event()

    class OldModel:
        def invoke(self, payload):
            started.set()
            assert release.wait(5)
            return "stale answer"

    class NewModel:
        def invoke(self, payload):
            return "current answer"

    decision = first_queue.enqueue(
        tenant_id=namespace, message="brand story", context={}, idempotency_key="stale-worker"
    )
    old = TaskWorker(
        queue=first_queue, store=store, agent=CustomerAgent(llm=OldModel()), result_ttl_seconds=60
    )
    new = TaskWorker(
        queue=second_queue, store=store, agent=CustomerAgent(llm=NewModel()), result_ttl_seconds=60
    )
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(old.run_once)
        assert started.wait(3)
        redis.delete(f"cs:lease:{namespace}:{decision.task_id}")
        assert second_queue.recover_processing_tasks() == 1
        assert new.run_once() == WorkerRunResult.PROCESSED
        release.set()
        assert pending.result(timeout=3) == WorkerRunResult.CANCELLED
    assert (
        store.get_result(tenant_id=namespace, task_id=decision.task_id).answer == "current answer"
    )
    assert redis.llen(second_queue.processing_queue_key) == 0


@pytest.mark.integration()
def test_real_redis_recovers_after_consumer_process_exits(
    real_redis_context: RealRedisContext,
) -> None:
    """消费者进程被终止后，租约到期的任务可由新 Worker 恢复。"""
    import subprocess
    import sys
    import time

    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.service.customer_agent import CustomerAgent

    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    store = RedisTaskStore(redis=redis, task_ttl_seconds=120)
    queue_key = f"cs:queue:{namespace}"
    processing_key = f"cs:processing:{namespace}"
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=10,
        queue_key=queue_key,
        processing_queue_key=processing_key,
        lease_seconds=2,
    )
    decision = queue.enqueue(
        tenant_id=namespace, message="brand story", context={}, idempotency_key="process-crash"
    )
    script = """
import os, sys, redis
from src.customer_service.concurrency.queue import RedisTaskQueue
from src.customer_service.concurrency.redis_store import RedisTaskStore
client = redis.Redis.from_url(os.environ['CUSTOMER_SERVICE_REDIS_URL'])
store = RedisTaskStore(redis=client, task_ttl_seconds=120)
queue = RedisTaskQueue(redis=client, store=store, max_global_queue_size=10,
                       max_tenant_queue_size=10, queue_key=sys.argv[1],
                       processing_queue_key=sys.argv[2], lease_seconds=2)
task = queue.dequeue()
assert task is not None and queue.claim_task(task)
os._exit(0)
"""
    child = subprocess.run(
        [sys.executable, "-c", script, queue_key, processing_key],
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert child.returncode == 0, child.stderr.decode(errors="replace")
    # 消费者退出后宿主重试同一消息，应继续引用原任务而非重复入队。
    retry = queue.enqueue(
        tenant_id=namespace,
        message="brand story",
        context={},
        idempotency_key="process-crash",
    )
    assert retry.task_id == decision.task_id
    assert queue.queue_length() == 0
    assert queue.recover_processing_tasks() == 0
    deadline = time.monotonic() + 6
    recovered = 0
    while not recovered and time.monotonic() < deadline:
        time.sleep(0.1)
        recovered = queue.recover_processing_tasks()
    assert recovered == 1

    class Model:
        def invoke(self, messages):
            return "recovered"

    worker = TaskWorker(
        queue=queue, store=store, agent=CustomerAgent(llm=Model()), result_ttl_seconds=60
    )
    assert worker.run_once() == WorkerRunResult.PROCESSED
    assert store.get_result(tenant_id=namespace, task_id=decision.task_id).answer == "recovered"
    assert queue.queue_length() == 0
    assert redis.llen(processing_key) == 0


@pytest.fixture()
def real_redis_context() -> Iterator[RealRedisContext]:
    """连接真实 Redis；不可用时跳过集成测试。"""
    redis_module = pytest.importorskip("redis")
    url = os.getenv("CUSTOMER_SERVICE_REDIS_URL", "redis://127.0.0.1:6379/0")
    client = redis_module.Redis.from_url(url, socket_timeout=1)
    try:
        client.ping()
    except redis_module.RedisError as exc:
        pytest.skip(f"Redis server is not available at {url}: {exc}")

    namespace = f"integration-{uuid.uuid4().hex}"
    try:
        yield RealRedisContext(redis=client, namespace=namespace)
    finally:
        keys = list(client.scan_iter(match=f"*{namespace}*"))
        if keys:
            client.delete(*keys)


@pytest.mark.integration()
def test_real_redis_queue_store_and_limiter_round_trip(
    real_redis_context: RealRedisContext,
) -> None:
    """验证真实 Redis 中任务入队、出队、结果保存和 LLM 并发令牌。"""
    redis = real_redis_context.redis
    namespace = real_redis_context.namespace
    tenant_id = f"tenant-{namespace}"
    store = RedisTaskStore(redis=redis, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
        queue_key=f"cs:queue:{namespace}",
        processing_queue_key=f"cs:processing:{namespace}",
    )

    first = queue.enqueue(
        tenant_id=tenant_id,
        message="brand policy",
        context={"locale": "zh-CN"},
        idempotency_key=f"idempotency-{namespace}",
    )
    second = queue.enqueue(
        tenant_id=tenant_id,
        message="brand policy",
        context={"locale": "zh-CN"},
        idempotency_key=f"idempotency-{namespace}",
    )

    assert first.status == QueueStatus.ACCEPTED
    assert second.task_id == first.task_id
    assert queue.queue_length() == 1

    task = queue.dequeue()
    assert task is not None
    assert task.id == first.task_id
    assert task.tenant_id == tenant_id
    assert queue.queue_length() == 0

    assert queue.claim_task(task)
    assert queue.save_result(task, TaskResult(answer="ok", llm_used=True, answer_mode="llm"), 60)

    saved = store.get_task(tenant_id=tenant_id, task_id=task.id)
    assert saved is not None
    assert store.get_result(tenant_id=tenant_id, task_id=task.id).answer == "ok"
    assert store.get_task(tenant_id=f"other-{namespace}", task_id=task.id) is None
    queue.ack(task)

    limiter = RedisConcurrencyLimiter(
        redis=redis,
        max_global_llm_concurrency=1,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=60,
    )
    assert limiter.acquire_llm(tenant_id=tenant_id, token_id=f"token-{namespace}").allowed is True
    assert (
        limiter.acquire_llm(
            tenant_id=f"other-{namespace}",
            token_id=f"token-other-{namespace}",
        ).reason
        == "global llm concurrency limit reached"
    )

    limiter.release_llm(tenant_id=tenant_id, token_id=f"token-{namespace}")
    assert limiter.snapshot().global_llm_in_use == 0
