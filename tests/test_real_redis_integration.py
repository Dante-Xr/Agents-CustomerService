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
from dataclasses import dataclass

import pytest

from src.customer_service.concurrency.limiters import RedisConcurrencyLimiter
from src.customer_service.concurrency.queue import QueueStatus, RedisTaskQueue
from src.customer_service.concurrency.redis_store import RedisTaskStore
from src.customer_service.concurrency.tasks import TaskResult


@dataclass(frozen=True)
class RealRedisContext:
    """真实 Redis 集成测试上下文。"""

    redis: object
    namespace: str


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

    store.save_result(
        tenant_id=tenant_id,
        task_id=task.id,
        result=TaskResult(answer="ok", llm_used=True, answer_mode="llm"),
        ttl_seconds=60,
    )

    saved = store.get_task(tenant_id=tenant_id, task_id=task.id)
    assert saved is not None
    assert store.get_result(tenant_id=tenant_id, task_id=task.id).answer == "ok"
    assert store.get_task(tenant_id=f"other-{namespace}", task_id=task.id) is None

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
