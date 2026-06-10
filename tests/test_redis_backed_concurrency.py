"""
?????2026-05-31
????v0.2.1
?????Redis ???? - Redis-backed queue/store/limiter
?????
1. ?? RedisTaskStore ?????????
2. ?? RedisTaskQueue ???????????????
3. ?? RedisConcurrencyLimiter ???/???????
"""

from src.customer_service.concurrency.limiters import RedisConcurrencyLimiter
from src.customer_service.concurrency.queue import QueueStatus, RedisTaskQueue
from src.customer_service.concurrency.redis_store import RedisTaskStore
from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus
from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
from src.customer_service.service.customer_agent import CustomerAgent


class FailingLLM:
    """测试用失败 LLM。"""

    def invoke(self, messages):
        """模拟模型供应商失败。"""
        raise RuntimeError("provider failed")


class FakeRedis:
    """??? Redis ????? redis-py ???????"""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.lists: dict[str, list[str]] = {}
        self.ttls: dict[str, int] = {}

    def setex(self, name: str, time: int, value: str) -> bool:
        self.values[name] = value
        self.ttls[name] = time
        return True

    def get(self, name: str):
        return self.values.get(name)

    def delete(self, *names: str) -> int:
        removed = 0
        for name in names:
            if name in self.values:
                removed += 1
                self.values.pop(name, None)
            if name in self.lists:
                removed += 1
                self.lists.pop(name, None)
        return removed

    def rpush(self, name: str, value: str) -> int:
        self.lists.setdefault(name, []).append(value)
        return len(self.lists[name])

    def lpush(self, name: str, value: str) -> int:
        self.lists.setdefault(name, []).insert(0, value)
        return len(self.lists[name])

    def lpop(self, name: str):
        values = self.lists.get(name, [])
        if not values:
            return None
        return values.pop(0)

    def llen(self, name: str) -> int:
        return len(self.lists.get(name, []))

    def lrem(self, name: str, count: int, value: str) -> int:
        values = self.lists.get(name, [])
        removed = 0
        remaining = []
        for item in values:
            if item == value and (count == 0 or removed < count):
                removed += 1
                continue
            remaining.append(item)
        self.lists[name] = remaining
        return removed

    def scan_iter(self, match: str):
        prefix = match.rstrip("*")
        for key in list(self.values):
            if key.startswith(prefix):
                yield key


def test_redis_task_store_saves_status_and_result_with_tenant_isolation() -> None:
    """RedisTaskStore ????????????? tenant ???"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=3600)
    task = ChatTask.create(tenant_id="tenant-a", message="brand", context={})

    store.save_task(task)
    store.update_task_status(tenant_id="tenant-a", task_id=task.id, status=TaskStatus.RUNNING)
    store.save_result(
        tenant_id="tenant-a",
        task_id=task.id,
        result=TaskResult(answer="ok", llm_used=True, answer_mode="llm"),
        ttl_seconds=60,
    )

    saved = store.get_task(tenant_id="tenant-a", task_id=task.id)
    assert saved is not None
    assert saved.status == TaskStatus.SUCCEEDED
    assert store.get_task(tenant_id="tenant-b", task_id=task.id) is None
    assert store.get_result(tenant_id="tenant-a", task_id=task.id).answer == "ok"


def test_redis_task_queue_enqueues_dequeues_and_reuses_idempotency_key() -> None:
    """RedisTaskQueue ????????????? task_id?"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=3600)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )

    first = queue.enqueue(
        tenant_id="tenant-a",
        message="brand",
        context={},
        idempotency_key="tenant-a:brand:zh-CN",
    )
    second = queue.enqueue(
        tenant_id="tenant-a",
        message="brand",
        context={},
        idempotency_key="tenant-a:brand:zh-CN",
    )

    assert first.status == QueueStatus.ACCEPTED
    assert second.task_id == first.task_id
    assert queue.queue_length() == 1
    task = queue.dequeue()
    assert task is not None
    assert task.id == first.task_id
    assert queue.queue_length() == 0


def test_redis_task_queue_ack_removes_processing_item() -> None:
    """RedisTaskQueue ack 应能清理 processing queue，避免任务残留。"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=3600)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )

    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand",
        context={},
        idempotency_key="tenant-a:brand:zh-CN",
    )
    task = queue.dequeue()

    assert task is not None
    assert task.id == decision.task_id
    assert redis.llen(queue.processing_queue_key) == 1

    queue.ack(task)

    assert redis.llen(queue.processing_queue_key) == 0


def test_redis_worker_rate_limit_requeue_clears_processing_item() -> None:
    """Redis worker 限流重排后应清理 processing，避免任务重复滞留。"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=3600)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    limiter = RedisConcurrencyLimiter(
        redis=redis,
        max_global_llm_concurrency=0,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=30,
    )
    queue.enqueue(tenant_id="tenant-a", message="brand", context={}, idempotency_key="brand")
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(),
        result_ttl_seconds=60,
        limiter=limiter,
    )

    assert worker.run_once() == WorkerRunResult.RATE_LIMITED

    assert redis.llen(queue.processing_queue_key) == 0
    assert queue.queue_length() == 1


def test_redis_worker_failed_retry_clears_processing_item() -> None:
    """Redis worker 失败重试后应清理 processing，只保留重新入队项。"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=3600)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    queue.enqueue(tenant_id="tenant-a", message="brand", context={}, idempotency_key="brand")
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=FailingLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.FAILED

    assert redis.llen(queue.processing_queue_key) == 0
    assert queue.queue_length() == 1


def test_redis_worker_dead_letter_clears_processing_item() -> None:
    """Redis worker 进入死信队列后应清理 processing。"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=3600)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    queue.enqueue(tenant_id="tenant-a", message="brand", context={}, idempotency_key="brand")
    task = queue.dequeue()
    assert task is not None
    redis.setex(f"cs:retry:{task.tenant_id}:{task.id}", 3600, str(queue.MAX_RETRIES))
    queue.requeue_front(task)
    queue.ack(task)
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=FailingLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.DEAD_LETTERED

    assert redis.llen(queue.processing_queue_key) == 0
    assert redis.llen(queue.dead_letter_key) == 1


def test_redis_task_queue_rejects_when_global_queue_is_full() -> None:
    """RedisTaskQueue ???????????????"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=3600)
    queue = RedisTaskQueue(
        redis=redis,
        store=store,
        max_global_queue_size=1,
        max_tenant_queue_size=5,
    )

    queue.enqueue(tenant_id="tenant-a", message="one", context={}, idempotency_key="one")
    rejected = queue.enqueue(tenant_id="tenant-b", message="two", context={}, idempotency_key="two")

    assert rejected.status == QueueStatus.REJECTED
    assert rejected.reason == "global queue is full"


def test_redis_concurrency_limiter_enforces_global_and_tenant_limits() -> None:
    """RedisConcurrencyLimiter ???????? LLM ?????"""
    redis = FakeRedis()
    limiter = RedisConcurrencyLimiter(
        redis=redis,
        max_global_llm_concurrency=2,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=30,
    )

    assert limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1").allowed is True
    tenant_rejected = limiter.acquire_llm(tenant_id="tenant-a", token_id="task-2")
    assert tenant_rejected.allowed is False
    assert tenant_rejected.reason == "tenant llm concurrency limit reached"
    assert limiter.acquire_llm(tenant_id="tenant-b", token_id="task-3").allowed is True
    global_rejected = limiter.acquire_llm(tenant_id="tenant-c", token_id="task-4")
    assert global_rejected.allowed is False
    assert global_rejected.reason == "global llm concurrency limit reached"

    limiter.release_llm(tenant_id="tenant-a", token_id="task-1")
    assert limiter.acquire_llm(tenant_id="tenant-c", token_id="task-4").allowed is True
    assert limiter.snapshot().global_llm_in_use == 2
