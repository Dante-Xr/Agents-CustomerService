"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M8 - ready/metrics/worker 心跳增强
功能变化：
1. 新增 RedisWorkerHeartbeat，用于 worker 周期性写入在线状态。
2. 新增 WorkerHeartbeatStatus，供 /ready 和 metrics 读取 worker 状态。
3. 通过固定 Redis key 避免 API 和 worker 之间引入额外数据库依赖。

【学习说明】
高并发队列系统里，API 进程只能说明“请求能不能入队”，不能说明
“后面有没有 worker 正在消费”。如果 worker 全部停止，请求仍可能被放进
Redis 队列，但用户会一直等不到 LLM 结果。

本模块使用 Redis 保存 worker 心跳：
- worker 每一轮循环调用 beat()，写入当前时间；
- API 的 /ready 和 /v1/metrics/concurrency 调用 status()；
- 如果心跳缺失或超过 TTL，就认为消费者不在线。

这是一种轻量级可观测性方案。它不能替代 Prometheus / Grafana，
但足够支撑本项目 v0.2.3 的本机开发和基础部署验收。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Protocol

WORKER_HEARTBEAT_KEY = "cs:worker:heartbeat"


class WorkerHeartbeatRedisLike(Protocol):
    """worker 心跳所需的 Redis 最小接口。"""

    def setex(self, name: str, time: int, value: str) -> object:
        """写入带 TTL 的 key。"""

    def get(self, name: str) -> object:
        """读取 key。"""


@dataclass(frozen=True)
class WorkerHeartbeatStatus:
    """worker 心跳读取结果。

    学习说明：
    dataclass 适合表示简单数据结构，比手写 __init__ 更省代码。
    frozen=True 表示对象创建后不再修改，避免多个地方误改同一个状态对象。
    """

    alive: bool
    detail: str
    worker_id: str | None = None
    last_seen_epoch: float | None = None

    def as_dict(self) -> dict[str, object]:
        """转换为 API 可直接返回的字典。

        学习说明：
        FastAPI 可以返回 dict。这里不用直接暴露 dataclass，是为了控制
        输出字段，后续如果增加内部字段也不会自动暴露到接口。
        """
        return {
            "alive": self.alive,
            "detail": self.detail,
            "worker_id": self.worker_id,
            "last_seen_epoch": self.last_seen_epoch,
        }


class RedisWorkerHeartbeat:
    """基于 Redis 的 worker 心跳。

    API 进程和 worker 进程共享同一个 Redis key：
    - worker 调用 beat() 写入当前时间；
    - API 调用 status() 判断最近一次心跳是否仍在 TTL 内。

    调试建议：
    1. 启动 Redis。
    2. 启动 worker：python -m src.customer_service.worker
    3. 使用 redis-cli get cs:worker:heartbeat 查看 JSON 内容。
    4. 停止 worker 后等待 30 秒，再访问 /ready 观察状态变化。
    """

    def __init__(
        self,
        *,
        redis: WorkerHeartbeatRedisLike,
        ttl_seconds: int = 30,
        worker_id: str = "default",
        key: str = WORKER_HEARTBEAT_KEY,
    ) -> None:
        self.redis = redis
        self.ttl_seconds = ttl_seconds
        self.worker_id = worker_id
        self.key = key

    def beat(self, *, now: float | None = None) -> WorkerHeartbeatStatus:
        """写入一次 worker 心跳。

        参数：
            now: 测试用时间戳。生产环境不传，函数内部使用 time.time()。

        返回：
            WorkerHeartbeatStatus，表示本次写入后的在线状态。
        """
        timestamp = now if now is not None else time.time()
        payload = {
            "worker_id": self.worker_id,
            "last_seen_epoch": timestamp,
        }
        self.redis.setex(
            self.key,
            self.ttl_seconds,
            json.dumps(payload, ensure_ascii=False),
        )
        return WorkerHeartbeatStatus(
            alive=True,
            detail="worker heartbeat is alive",
            worker_id=self.worker_id,
            last_seen_epoch=timestamp,
        )

    def status(self, *, now: float | None = None) -> WorkerHeartbeatStatus:
        """读取当前 worker 心跳状态。

        学习说明：
        这个方法只是把对象自身的 redis、ttl、key 传给通用函数
        read_worker_heartbeat。这样 API 层不一定要创建完整对象，也可以
        直接调用通用函数读取心跳。
        """
        return read_worker_heartbeat(
            redis=self.redis,
            ttl_seconds=self.ttl_seconds,
            key=self.key,
            now=now,
        )


def read_worker_heartbeat(
    *,
    redis: WorkerHeartbeatRedisLike | None,
    ttl_seconds: int = 30,
    key: str = WORKER_HEARTBEAT_KEY,
    now: float | None = None,
) -> WorkerHeartbeatStatus:
    """从 Redis 读取 worker 心跳状态，读取失败时返回安全的离线状态。

    异常设计：
    /ready 和 metrics 不能因为 Redis 读心跳异常而直接 500。
    这里把异常转换成 alive=False，让调用方用 503 或指标值表达问题。
    """
    if redis is None:
        return WorkerHeartbeatStatus(alive=False, detail="redis client is not initialized")

    try:
        raw = redis.get(key)
    except Exception:
        return WorkerHeartbeatStatus(alive=False, detail="worker heartbeat is unavailable")

    if raw is None:
        return WorkerHeartbeatStatus(alive=False, detail="worker heartbeat is missing")

    try:
        payload = json.loads(_decode_redis_text(raw))
        last_seen = float(payload["last_seen_epoch"])
        worker_id = str(payload.get("worker_id") or "default")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return WorkerHeartbeatStatus(alive=False, detail="worker heartbeat is invalid")

    current_time = now if now is not None else time.time()
    if current_time - last_seen > ttl_seconds:
        return WorkerHeartbeatStatus(
            alive=False,
            detail="worker heartbeat is stale",
            worker_id=worker_id,
            last_seen_epoch=last_seen,
        )

    return WorkerHeartbeatStatus(
        alive=True,
        detail="worker heartbeat is alive",
        worker_id=worker_id,
        last_seen_epoch=last_seen,
    )


def _decode_redis_text(raw: object) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8")
    return str(raw)
