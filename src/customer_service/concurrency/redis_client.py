"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 16 - 增加 Redis 连接和健康检查
功能变化：
1. 新增 RedisHealthStatus 和 RedisHealth，统一描述 Redis 健康状态。
2. 新增 RedisClient.health，屏蔽底层 ping 异常并返回安全状态。
3. 为后续队列、任务状态和限流模块提供 Redis 连接入口。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class RedisLike(Protocol):
    """Redis client 需要的最小接口。"""

    def ping(self) -> bool:
        """检查 Redis 连接是否可用。"""


class RedisHealthStatus(StrEnum):
    """Redis 健康状态。"""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DISABLED = "disabled"


@dataclass(frozen=True)
class RedisHealth:
    """Redis 健康检查结果。"""

    status: RedisHealthStatus
    detail: str


class RedisClient:
    """Redis 连接封装，供队列、任务状态和限流模块复用。"""

    def __init__(self, *, redis: RedisLike | None, url: str | None) -> None:
        self.redis = redis
        self.url = url

    def health(self) -> RedisHealth:
        """返回 Redis 健康状态，不向上抛出底层连接异常。"""
        if not self.url:
            return RedisHealth(
                status=RedisHealthStatus.DISABLED,
                detail="redis url is not configured",
            )
        if self.redis is None:
            return RedisHealth(
                status=RedisHealthStatus.UNAVAILABLE,
                detail="redis client is not initialized",
            )

        try:
            self.redis.ping()
        except Exception as exc:
            return RedisHealth(status=RedisHealthStatus.UNAVAILABLE, detail=str(exc))
        return RedisHealth(status=RedisHealthStatus.AVAILABLE, detail="ok")


def create_redis_client(*, url: str | None, socket_timeout_seconds: int = 2) -> RedisClient:
    """按 URL 创建 RedisClient；未安装 redis 依赖或未配置 URL 时返回安全降级对象。"""
    if not url:
        return RedisClient(redis=None, url=None)

    try:
        from redis import Redis
    except ModuleNotFoundError:
        return RedisClient(redis=None, url=url)

    return RedisClient(
        redis=Redis.from_url(url, socket_timeout=socket_timeout_seconds, decode_responses=True),
        url=url,
    )
