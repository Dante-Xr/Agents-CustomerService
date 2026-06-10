"""
?????2026-05-31
????v0.2.1
?????Redis ???? - worker ?????
?????
1. ?? worker loop ???
2. ?? Redis worker ?????
3. ?? worker ???????????
"""

from src.customer_service.concurrency.heartbeat import RedisWorkerHeartbeat
from src.customer_service.concurrency.worker import WorkerRunResult
from src.customer_service.core.config import (
    AppConfig,
    ConcurrencyConfig,
    RedisConfig,
    SecurityConfig,
)
from src.customer_service.worker import build_worker, run_worker_loop


class FakeLoopWorker:
    """??? worker?????????"""

    def __init__(self, results: list[WorkerRunResult]) -> None:
        self.results = results
        self.calls = 0

    def run_once(self) -> WorkerRunResult:
        self.calls += 1
        return self.results.pop(0) if self.results else WorkerRunResult.IDLE


class FakeRedis:
    """??? Redis ???"""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.lists: dict[str, list[str]] = {}

    def ping(self) -> bool:
        return True

    def setex(self, name: str, time: int, value: str) -> bool:
        self.values[name] = value
        return True

    def get(self, name: str):
        return self.values.get(name)

    def delete(self, *names: str) -> int:
        for name in names:
            self.values.pop(name, None)
        return len(names)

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
        return 0

    def scan_iter(self, match: str):
        return iter(())


def _redis_queue_config() -> AppConfig:
    return AppConfig(
        redis=RedisConfig(url="redis://redis:6379/0"),
        concurrency=ConcurrencyConfig(mode="redis_queue"),
        security=SecurityConfig(),
        service_token="test-token",
        hmac_secret="test-secret",
    )


def test_run_worker_loop_sleeps_only_when_idle() -> None:
    """worker loop ???????? idle ?? sleep?"""
    worker = FakeLoopWorker([WorkerRunResult.PROCESSED, WorkerRunResult.IDLE])
    sleep_calls: list[float] = []

    run_worker_loop(worker=worker, idle_sleep_seconds=0.5, stop_after=2, sleep=sleep_calls.append)

    assert worker.calls == 2
    assert sleep_calls == [0.5]


def test_run_worker_loop_writes_heartbeat_each_iteration() -> None:
    """worker loop 每轮都应写入心跳，便于 API /ready 判断消费者是否在线。"""
    worker = FakeLoopWorker([WorkerRunResult.PROCESSED, WorkerRunResult.IDLE])
    heartbeat = RedisWorkerHeartbeat(redis=FakeRedis(), ttl_seconds=30, worker_id="worker-a")

    run_worker_loop(
        worker=worker,
        idle_sleep_seconds=0.5,
        stop_after=2,
        sleep=lambda _: None,
        heartbeat=heartbeat,
    )

    assert worker.calls == 2
    assert heartbeat.status().alive is True


def test_redis_worker_heartbeat_reports_stale_status() -> None:
    """Redis worker 心跳应能区分在线和过期，避免 /ready 误判。"""
    heartbeat = RedisWorkerHeartbeat(redis=FakeRedis(), ttl_seconds=30, worker_id="worker-a")

    heartbeat.beat(now=100.0)

    assert heartbeat.status(now=110.0).alive is True
    stale = heartbeat.status(now=140.1)
    assert stale.alive is False
    assert stale.detail == "worker heartbeat is stale"


def test_build_worker_uses_redis_backed_components() -> None:
    """redis_queue ??? build_worker ?????? Redis ??? TaskWorker?"""
    redis = FakeRedis()
    worker = build_worker(config=_redis_queue_config(), redis=redis)

    assert worker.queue.__class__.__name__ == "RedisTaskQueue"
    assert worker.store.__class__.__name__ == "RedisTaskStore"
    assert worker.limiter.__class__.__name__ == "RedisConcurrencyLimiter"
