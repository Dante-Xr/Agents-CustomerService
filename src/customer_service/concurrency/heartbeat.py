"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M8 - ready/metrics/worker 心跳增强
功能变化：
1. 新增 RedisWorkerHeartbeat，用于 worker 周期性写入在线状态。
2. 新增 WorkerHeartbeatStatus，供 /ready 和 metrics 读取 worker 状态。
3. 通过固定 Redis key 避免 API 和 worker 之间引入额外数据库依赖。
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
    """worker 心跳读取结果。"""

    alive: bool
    detail: str
    worker_id: str | None = None
    last_seen_epoch: float | None = None

    def as_dict(self) -> dict[str, object]:
        """转换为 API 可直接返回的字典。"""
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
        """写入一次 worker 心跳。"""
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
        """读取当前 worker 心跳状态。"""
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
    """从 Redis 读取 worker 心跳状态，读取失败时返回安全的离线状态。"""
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
