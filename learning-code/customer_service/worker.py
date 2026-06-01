"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M7 - Worker 可靠消费
功能变化：
1. 新增 build_worker 使用 RedisTaskQueue、RedisTaskStore 和 RedisConcurrencyLimiter。
2. 新增 run_worker_loop 轮询 worker，idle 时 sleep。
3. main() 为 worker CLI 入口，读取配置后启动轮询。
"""

from __future__ import annotations

import time
from collections.abc import Callable

from src.customer_service.concurrency.limiters import RedisConcurrencyLimiter
from src.customer_service.concurrency.queue import RedisTaskQueue
from src.customer_service.concurrency.redis_client import create_redis_client
from src.customer_service.concurrency.redis_store import RedisTaskStore
from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
from src.customer_service.core.config import AppConfig, load_config
from src.customer_service.service.customer_agent import CustomerAgent


def build_worker(*, config: AppConfig, redis=None) -> TaskWorker:
    """根据配置构建 Redis-backed worker。"""
    redis_object = redis
    if redis_object is None:
        redis_client = create_redis_client(
            url=config.redis.url,
            socket_timeout_seconds=config.redis.socket_timeout_seconds,
        )
        redis_object = redis_client.redis
    if redis_object is None:
        raise RuntimeError("Redis worker requires a configured Redis client")

    store = RedisTaskStore(
        redis=redis_object,
        task_ttl_seconds=config.concurrency.task_ttl_seconds,
    )
    queue = RedisTaskQueue(
        redis=redis_object,
        store=store,
        max_global_queue_size=config.concurrency.max_global_queue_size,
        max_tenant_queue_size=config.concurrency.max_tenant_queue_size,
    )
    limiter = RedisConcurrencyLimiter(
        redis=redis_object,
        max_global_llm_concurrency=config.concurrency.max_global_llm_concurrency,
        max_tenant_llm_concurrency=config.concurrency.max_tenant_llm_concurrency,
        token_ttl_seconds=config.concurrency.task_ttl_seconds,
    )
    return TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(),
        result_ttl_seconds=config.concurrency.result_ttl_seconds,
        limiter=limiter,
    )


def run_worker_loop(
    *,
    worker: TaskWorker,
    idle_sleep_seconds: float = 1.0,
    stop_after: int | None = None,
    sleep: Callable[[float], object] = time.sleep,
) -> None:
    """运行 worker 轮询，stop_after 用于测试时限制运行次数。"""
    runs = 0
    while stop_after is None or runs < stop_after:
        result = worker.run_once()
        runs += 1
        if result == WorkerRunResult.IDLE:
            sleep(idle_sleep_seconds)


def main() -> None:
    """worker CLI 入口。"""
    config = load_config()
    worker = build_worker(config=config)
    run_worker_loop(worker=worker, idle_sleep_seconds=config.concurrency.dequeue_block_seconds)


if __name__ == "__main__":
    main()
