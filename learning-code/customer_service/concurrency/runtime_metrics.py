"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M8 - ready / metrics / worker 心跳增强
功能变化：
1. 新增运行期指标计数器，用于记录失败、超时、重试、降级等事件。
2. 支持 InMemoryRuntimeMetrics，便于 Redis 不可用时仍能在本进程观测降级次数。
3. 支持 RedisRuntimeMetrics，便于 API 和 worker 进程共享计数。

【学习说明】
metrics 的核心价值是“让问题可见”。队列系统常见问题包括：
- LLM 调用失败了多少次；
- 超时了多少次；
- 任务被重新入队多少次；
- Redis 不可用时触发了多少次降级；
- 队列满或限流导致多少请求被拒绝。

这些计数不直接影响业务结果，但能帮助你判断系统是否稳定。
本模块同时提供内存版和 Redis 版：
- 内存版适合单进程测试和 Redis 不可用时的临时降级观测；
- Redis 版适合 API 和 worker 分进程运行时共享指标。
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
    """运行期指标写入和读取接口。

    学习说明：
    Protocol 是 Python 的“结构化类型”能力。
    只要对象实现 increment 和 snapshot，就可以被当作 RuntimeMetrics 使用，
    不需要继承同一个父类。
    """

    def increment(self, name: str, amount: int = 1) -> None:
        """递增指定指标。"""

    def snapshot(self) -> dict[str, int]:
        """返回当前指标快照。"""


class InMemoryRuntimeMetrics:
    """进程内运行期指标，用于本地测试和 Redis 不可用降级模式。

    调试建议：
    写单元测试时优先用它，因为它不依赖 Redis server，测试速度快且稳定。
    """

    def __init__(self) -> None:
        self._values = {name: 0 for name in RUNTIME_METRIC_NAMES}

    def increment(self, name: str, amount: int = 1) -> None:
        """递增指标；未知指标会被忽略，避免指标名拼错导致接口失败。

        参数：
            name: 指标名，例如 failed_total。
            amount: 增量，默认每次加 1。
        """
        if name in self._values:
            self._values[name] += amount

    def snapshot(self) -> dict[str, int]:
        """返回所有运行期指标，缺失值默认为 0。"""
        return dict(self._values)


class RedisRuntimeMetrics:
    """Redis 支持的运行期指标，供 API 和 worker 跨进程共享。

    学习说明：
    API 和 worker 是两个独立进程，不能共享 Python 内存。
    因此生产形态下需要把指标放进 Redis 这类外部存储。
    """

    def __init__(self, *, redis, ttl_seconds: int = 3600) -> None:
        self.redis = redis
        self.ttl_seconds = ttl_seconds

    def increment(self, name: str, amount: int = 1) -> None:
        """递增 Redis 指标，兼容不支持 incrby 的测试 Redis。

        redis-py 支持 incrby，但项目里的 FakeRedis 不一定实现。
        这里做兼容分支，能让生产代码和测试假对象共用同一个类。
        """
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
