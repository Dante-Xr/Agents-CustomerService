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
    """Redis 连接封装，供队列、任务状态和限流模块复用。学习镜像中可重点观察 health 方法如何把异常转换为状态值。"""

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
        redis=Redis.from_url(url, socket_timeout=socket_timeout_seconds),
        url=url,
    )
# 学习说明：v0.2.0 高并发结构
# 这个学习镜像文件用于理解运行版代码，不作为生产部署来源。
# async 表示 API 入口尽快返回；Redis 用于队列、状态、限流和结果共享。
# 队列用于削峰和背压；worker 用于执行 LLM 慢任务；限流用于保护全局和租户级并发。
# 调试建议：先跑对应 pytest，再看任务状态、队列长度、Redis 健康状态和 limiter snapshot。
