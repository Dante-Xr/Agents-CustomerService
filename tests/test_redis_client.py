"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 16 - 增加 Redis 连接和健康检查
功能变化：
1. 新增 Redis client 健康检查测试。
2. 新增 Redis 不可用时不抛出原始异常的测试。
3. 新增未配置 Redis URL 时 disabled 状态测试。
"""

from src.customer_service.concurrency.redis_client import (
    RedisClient,
    RedisHealth,
    RedisHealthStatus,
)


class FakeRedisOk:
    """测试用 Redis 对象，模拟 ping 成功。"""

    def ping(self) -> bool:
        return True


class FakeRedisDown:
    """测试用 Redis 对象，模拟连接失败。"""

    def ping(self) -> bool:
        raise TimeoutError("redis timeout")


def test_redis_client_reports_available_when_ping_succeeds() -> None:
    """Redis ping 成功时，健康状态应为 available。"""
    client = RedisClient(redis=FakeRedisOk(), url="redis://127.0.0.1:6379/0")

    health = client.health()

    assert health == RedisHealth(status=RedisHealthStatus.AVAILABLE, detail="ok")


def test_redis_client_reports_unavailable_when_ping_fails() -> None:
    """Redis ping 失败时，应返回 unavailable 状态而不是抛出底层异常。"""
    client = RedisClient(redis=FakeRedisDown(), url="redis://127.0.0.1:6379/0")

    health = client.health()

    assert health.status == RedisHealthStatus.UNAVAILABLE
    assert "redis timeout" in health.detail


def test_redis_client_reports_disabled_when_url_is_missing() -> None:
    """未配置 Redis URL 时，应返回 disabled 状态。"""
    client = RedisClient(redis=None, url=None)

    health = client.health()

    assert health == RedisHealth(
        status=RedisHealthStatus.DISABLED,
        detail="redis url is not configured",
    )
