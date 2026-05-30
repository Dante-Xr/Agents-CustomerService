"""
?????2026-05-31
????v0.2.1
?????Redis ???? - ?????
?????
1. ?? create_app ?????
2. ??????? chat?tasks?metrics ???
3. ?? redis_queue ??? Chat API ????????????
"""

from fastapi.testclient import TestClient

from src.customer_service.core.config import (
    AppConfig,
    ConcurrencyConfig,
    RedisConfig,
    SecurityConfig,
)
from src.customer_service.main import create_app


class FakeRedis:
    """??? Redis ???? app factory ?????"""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.lists: dict[str, list[str]] = {}
        self.ttls: dict[str, int] = {}

    def ping(self) -> bool:
        return True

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

    def scan_iter(self, match: str):
        prefix = match.rstrip("*")
        for key in list(self.values):
            if key.startswith(prefix):
                yield key


class FakeRedisDown(FakeRedis):
    """?? Redis ping ???"""

    def ping(self) -> bool:
        raise TimeoutError("redis timeout")


def _redis_queue_config() -> AppConfig:
    return AppConfig(
        redis=RedisConfig(url="redis://redis:6379/0"),
        concurrency=ConcurrencyConfig(mode="redis_queue"),
        security=SecurityConfig(),
        service_token="test-token",
        hmac_secret="test-secret",
    )


def test_create_app_mounts_tasks_and_metrics_when_redis_queue_enabled() -> None:
    """redis_queue ?????????????????"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedis()))

    chat_response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "brand story", "context": {}, "locale": "zh-CN"},
    )
    assert chat_response.status_code == 200
    task_id = chat_response.json()["data"]["task_id"]
    assert chat_response.json()["data"]["answer_mode"] == "queued"

    task_response = client.get(f"/v1/tasks/{task_id}", params={"tenant_id": "tenant-a"})
    assert task_response.status_code == 200
    assert task_response.json()["data"]["status"] == "queued"

    metrics_response = client.get("/v1/metrics/concurrency")
    assert metrics_response.status_code == 200
    assert metrics_response.json()["data"]["queue_length"] == 1


def test_create_app_health_reports_redis_status_when_configured() -> None:
    """?? Redis ? /health ??? Redis ?????"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedis()))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["redis_status"] == "available"



def test_create_app_degrades_llm_request_when_redis_is_unavailable() -> None:
    """redis_queue ??? Redis ?????LLM ??? fallback??????? LLM?"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedisDown()))

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "brand story", "context": {}, "locale": "zh-CN"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["answer_mode"] == "fallback"
    assert payload["data"]["llm_used"] is False
    assert "??" in payload["data"]["answer"]


def test_create_app_keeps_rule_reply_when_redis_is_unavailable() -> None:
    """redis_queue ??? Redis ??????????????"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedisDown()))

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "hello", "context": {}, "locale": "zh-CN"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["answer_mode"] == "rule"
    assert payload["data"]["llm_used"] is False
