"""
开发日期：2026-05-31
版本号：v0.2.1
关联任务：Redis 队列、任务存储及并发限制
功能变化：
1. 验证 RedisTaskStore 的状态和结果读写。
2. 验证 RedisTaskQueue 的重试、清理和幂等行为。
3. 验证 RedisConcurrencyLimiter 的领取与释放。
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

    def lrange(self, name: str, start: int, end: int) -> list[str]:
        values = self.lists.get(name, [])
        resolved_end = None if end == -1 else end + 1
        return values[start:resolved_end]

    def scan_iter(self, match: str):
        prefix = match.rstrip("*")
        for key in list(self.values):
            if key.startswith(prefix):
                yield key


class AtomicLimiterRedis(FakeRedis):
    """用于验证 RedisConcurrencyLimiter 必须走原子脚本路径的 Redis 替身。"""

    def __init__(self) -> None:
        super().__init__()
        self.registered_script = ""
        self.script_calls: list[tuple[list[str], list[object]]] = []

    def register_script(self, script: str):
        self.registered_script = script

        def run_script(*, keys: list[str], args: list[object]):
            self.script_calls.append((keys, args))
            token_key = keys[0]
            tenant_id = str(args[0])
            if self.get(token_key) is not None:
                return ["accepted"]
            self.setex(token_key, int(args[3]), tenant_id)
            return ["accepted"]

        return run_script

    def scan_iter(self, match: str):
        raise AssertionError("atomic acquire must not scan before writing")


def test_redis_task_store_reads_old_result_without_metadata() -> None:
    """升级前仅包含三个字段的结果仍可安全读取。"""
    redis = FakeRedis()
    redis.setex("cs:result:tenant-a:task-old", 60,
                '{"answer":"old","llm_used":true,"answer_mode":"llm"}')
    result = RedisTaskStore(redis=redis, task_ttl_seconds=60).get_result(
        tenant_id="tenant-a", task_id="task-old"
    )
    assert result.answer == "old"
    assert result.intent is None
    assert result.knowledge_sources == ()
    assert result.missing_fields == ()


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


def test_non_atomic_idempotency_mapping_expires_with_task() -> None:
    """任务过期后幂等映射不得继续指向已不存在的任务。"""
    redis = FakeRedis()
    store = RedisTaskStore(redis=redis, task_ttl_seconds=20)
    queue = RedisTaskQueue(redis=redis, store=store, max_global_queue_size=10,
                           max_tenant_queue_size=5)
    queue.enqueue(tenant_id="tenant-a", message="brand", context={}, idempotency_key="key")
    assert redis.ttls[queue._idempotency_key("tenant-a", "key")] <= 20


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


def test_redis_task_queue_recovers_processing_item_after_worker_crash() -> None:
    """worker 崩溃后 processing 中的任务应可恢复回等待队列。"""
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
    assert queue.queue_length() == 0
    assert redis.llen(queue.processing_queue_key) == 1

    recovered = queue.recover_processing_tasks()

    assert recovered == 1
    assert redis.llen(queue.processing_queue_key) == 0
    assert queue.queue_length() == 1
    recovered_task = queue.dequeue()
    assert recovered_task is not None
    assert recovered_task.id == decision.task_id


def test_redis_task_queue_marks_running_processing_task_as_queued_when_recovered() -> None:
    """已进入 running 的 processing 任务恢复后应重新变成 queued。"""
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
    store.update_task_status(
        tenant_id="tenant-a",
        task_id=task.id,
        status=TaskStatus.RUNNING,
    )

    assert queue.recover_processing_tasks() == 1

    recovered = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert recovered is not None
    assert recovered.status == TaskStatus.QUEUED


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


def test_redis_concurrency_limiter_uses_atomic_script_for_acquire() -> None:
    """Redis LLM 并发令牌获取必须通过原子脚本完成，避免 scan 后 set 的竞态。"""
    redis = AtomicLimiterRedis()
    limiter = RedisConcurrencyLimiter(
        redis=redis,
        max_global_llm_concurrency=1,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=30,
    )

    decision = limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1")

    assert decision.allowed is True
    assert redis.script_calls
    assert "SETEX" in redis.registered_script.upper()


def test_redis_concurrency_snapshot_ignores_atomic_zset_keys() -> None:
    """snapshot 只统计真实 token key，不应把原子脚本使用的 zset key 算作令牌。"""
    redis = FakeRedis()
    redis.values["cs:semaphore:tenant:tenant-a:llm"] = "zset-placeholder"
    redis.values["cs:semaphore:tenant:tenant-a:llm:task-1"] = "tenant-a"
    limiter = RedisConcurrencyLimiter(
        redis=redis,
        max_global_llm_concurrency=10,
        max_tenant_llm_concurrency=10,
        token_ttl_seconds=30,
    )

    snapshot = limiter.snapshot()

    assert snapshot.global_llm_in_use == 1
    assert snapshot.tenant_llm_in_use == {"tenant-a": 1}
