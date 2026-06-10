"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M8 - ready / metrics / worker 心跳增强
功能变化：
1. 新增运行期指标计数器，用于记录失败、超时、重试、降级等事件。
2. 支持 InMemoryRuntimeMetrics，便于 Redis 不可用时仍能在本进程观测降级次数。
3. 支持 RedisRuntimeMetrics，便于 API 和 worker 进程共享计数。
"""

from __future__ import annotations

from typing import Protocol

RUNTIME_METRIC_NAMES = (
    "failed_total",
    "timeout_total",
    "retry_total",
    "degraded_total",
    "rejected_total",
    "rate_limited_total",
    "dead_letter_total",
)


class RuntimeMetrics(Protocol):
    """运行期指标写入和读取接口。"""

    def increment(self, name: str, amount: int = 1) -> None:
        """递增指定指标。"""

    def snapshot(self) -> dict[str, int]:
        """返回当前指标快照。"""


class InMemoryRuntimeMetrics:
    """进程内运行期指标，用于本地测试和 Redis 不可用降级模式。"""

    def __init__(self) -> None:
        self._values = {name: 0 for name in RUNTIME_METRIC_NAMES}

    def increment(self, name: str, amount: int = 1) -> None:
        """递增指标；未知指标会被忽略，避免指标名拼错导致接口失败。"""
        if name in self._values:
            self._values[name] += amount

    def snapshot(self) -> dict[str, int]:
        """返回所有运行期指标，缺失值默认为 0。"""
        return dict(self._values)


class RedisRuntimeMetrics:
    """Redis 支持的运行期指标，供 API 和 worker 跨进程共享。"""

    def __init__(self, *, redis, ttl_seconds: int = 3600) -> None:
        self.redis = redis
        self.ttl_seconds = ttl_seconds

    def increment(self, name: str, amount: int = 1) -> None:
        """递增 Redis 指标，兼容不支持 incrby 的测试 Redis。"""
        if name not in RUNTIME_METRIC_NAMES:
            return
        key = self._key(name)
        if hasattr(self.redis, "incrby"):
            self.redis.incrby(key, amount)
            return

        raw = self.redis.get(key)
        current = int(_decode_redis_text(raw)) if raw is not None else 0
        self.redis.setex(key, self.ttl_seconds, str(current + amount))

    def snapshot(self) -> dict[str, int]:
        """读取所有运行期指标。"""
        result: dict[str, int] = {}
        for name in RUNTIME_METRIC_NAMES:
            raw = self.redis.get(self._key(name))
            result[name] = int(_decode_redis_text(raw)) if raw is not None else 0
        return result

    @staticmethod
    def _key(name: str) -> str:
        return f"cs:metrics:{name}"


def _decode_redis_text(raw: object) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8")
    return str(raw)
