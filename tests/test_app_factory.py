"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 综合测试适配
功能变化：
1. 测试 create_app 工厂函数。
2. redis_queue 模式下注册 chat、tasks、metrics 路由。
3. redis_queue 模式下 Chat API 返回 queued 或合理降级。
4. v0.2.2: 适配认证基线，测试携带 Bearer Token。
"""

from fastapi.testclient import TestClient
from pydantic import SecretStr

from src.customer_service.concurrency.heartbeat import RedisWorkerHeartbeat
from src.customer_service.core.config import (
    AppConfig,
    ConcurrencyConfig,
    ContentStorageConfig,
    ObservabilityConfig,
    RateLimitConfig,
    RedisConfig,
    SecurityConfig,
)
from src.customer_service.main import create_app

# v0.2.2: 测试用认证头
AUTH_HEADERS = {"Authorization": "Bearer test-token"}


def test_identified_requests_fail_closed_when_queue_client_is_missing() -> None:
    """配置持久协调时，缺少 Redis 客户端不能绕过已有队列意图。"""
    config = AppConfig(
        redis=RedisConfig(url=None), concurrency=ConcurrencyConfig(mode="redis_queue"),
        content_storage=ContentStorageConfig(backend="postgres"),
        content_database_url=SecretStr("postgresql://unused/test"),
        service_token="test-token", hmac_secret="test-secret",
    )
    client = TestClient(create_app(config=config))
    body = {"tenant_id": "tenant-a", "message": "hello", "customer_id": "buyer",
            "conversation_id": "session", "message_id": "message"}
    assert client.post("/v1/chat", json=body, headers=AUTH_HEADERS).status_code == 503
    assert client.post("/v1/chat", json={"tenant_id": "tenant-a", "message": "hello"},
                       headers=AUTH_HEADERS).status_code == 200


class FakeRedis:
    """模拟 Redis 客户端，供 app factory 测试使用。"""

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

    def incrby(self, name: str, amount: int = 1) -> int:
        value = int(self.values.get(name, "0")) + amount
        self.values[name] = str(value)
        return value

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
    """模拟 Redis ping 失败。"""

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
    """redis_queue 模式下应注册全部公开 API 路由。v0.2.2: 需要 Bearer Token。"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedis()))

    chat_response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "brand story", "context": {}, "locale": "zh-CN"},
        headers=AUTH_HEADERS,
    )
    assert chat_response.status_code == 200
    task_id = chat_response.json()["data"]["task_id"]
    assert chat_response.json()["data"]["answer_mode"] == "queued"

    task_response = client.get(
        f"/v1/tasks/{task_id}",
        params={"tenant_id": "tenant-a"},
        headers=AUTH_HEADERS,
    )
    assert task_response.status_code == 200
    assert task_response.json()["data"]["status"] == "queued"

    metrics_response = client.get("/v1/metrics/concurrency", headers=AUTH_HEADERS)
    assert metrics_response.status_code == 200
    assert metrics_response.json()["data"]["queue_length"] == 1
    runtime_metrics = metrics_response.json()["data"]["runtime_metrics"]
    assert runtime_metrics["failed_total"] == 0
    assert runtime_metrics["timeout_total"] == 0
    assert runtime_metrics["retry_total"] == 0
    assert runtime_metrics["degraded_total"] == 0


def test_tenant_scoped_token_rejects_cross_tenant_chat(monkeypatch) -> None:
    """生产 tenant token 映射必须由服务端决定 tenant scope。"""
    monkeypatch.setenv("TENANT_A_TOKEN", "tenant-a-token")
    config = _redis_queue_config().model_copy(
        update={
            "security": SecurityConfig(
                tenant_token_envs={"tenant-a": "TENANT_A_TOKEN"},
                require_tenant_token_mapping=True,
            )
        }
    )
    client = TestClient(create_app(config=config, redis=FakeRedis()))
    headers = {"Authorization": "Bearer tenant-a-token"}

    allowed = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "brand story", "context": {}},
        headers=headers,
    )
    rejected = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-b", "message": "brand story", "context": {}},
        headers=headers,
    )

    assert allowed.status_code == 200
    assert rejected.status_code == 403


def test_create_app_health_reports_redis_status_when_configured() -> None:
    """配置 Redis 后 /health 应报告 Redis 状态。"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedis()))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["redis_status"] == "available"


def test_ready_and_metrics_include_worker_heartbeat_for_redis_queue() -> None:
    """redis_queue 模式下 /ready 和 metrics 应暴露 worker 心跳状态。"""
    redis = FakeRedis()
    RedisWorkerHeartbeat(redis=redis, ttl_seconds=30, worker_id="worker-a").beat()
    client = TestClient(create_app(config=_redis_queue_config(), redis=redis))

    ready_response = client.get("/ready")
    metrics_response = client.get("/v1/metrics/concurrency", headers=AUTH_HEADERS)

    assert ready_response.status_code == 200
    ready_payload = ready_response.json()
    assert ready_payload["worker_heartbeat"]["alive"] is True
    assert ready_payload["worker_heartbeat"]["worker_id"] == "worker-a"

    assert metrics_response.status_code == 200
    metrics_payload = metrics_response.json()
    assert metrics_payload["data"]["worker_heartbeat"]["alive"] is True
    assert metrics_payload["data"]["worker_heartbeat"]["worker_id"] == "worker-a"


def test_create_app_degrades_llm_request_when_redis_is_unavailable() -> None:
    """队列不可用时返回 503，不声称未确认的任务已经完成。"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedisDown()))

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "brand story", "context": {}, "locale": "zh-CN"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "task service unavailable"

    metrics_response = client.get("/v1/metrics/concurrency", headers=AUTH_HEADERS)
    assert metrics_response.status_code == 200
    runtime_metrics = metrics_response.json()["data"]["runtime_metrics"]
    assert runtime_metrics["degraded_total"] == 0


def test_redis_recovery_after_startup_restores_queue_without_restart() -> None:
    """启动时 Redis 不通，恢复后 /ready、/health 和聊天队列应一致。"""

    class RecoveringRedis(FakeRedis):
        available = False

        def ping(self):
            if not self.available:
                raise ConnectionError("offline")
            return True

    redis = RecoveringRedis()
    client = TestClient(create_app(config=_redis_queue_config(), redis=redis))
    body = {"tenant_id": "tenant-a", "message": "brand story", "context": {}}
    assert client.post("/v1/chat", json=body, headers=AUTH_HEADERS).status_code == 503
    identified_rule = {
        **body,
        "message": "hello",
        "customer_id": "buyer",
        "conversation_id": "conv",
        "message_id": "msg",
    }
    assert client.post("/v1/chat", json=identified_rule, headers=AUTH_HEADERS).status_code == 503
    assert client.get("/health").json()["redis_status"] == "unavailable"
    assert client.get("/ready").status_code == 503

    redis.available = True
    RedisWorkerHeartbeat(redis=redis, worker_id="worker-a").beat()
    assert client.get("/health").json()["redis_status"] == "available"
    assert client.get("/ready").status_code == 200
    response = client.post("/v1/chat", json=body, headers=AUTH_HEADERS)
    assert response.status_code == 200
    assert response.json()["data"]["answer_mode"] == "queued"
    task_id = response.json()["data"]["task_id"]
    assert (
        client.get(
            f"/v1/tasks/{task_id}", params={"tenant_id": "tenant-a"}, headers=AUTH_HEADERS
        ).json()["data"]["status"]
        == "queued"
    )


def test_create_app_keeps_rule_reply_when_redis_is_unavailable() -> None:
    """redis_queue 模式下 Redis 不可用时应保持规则命中回复。"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedisDown()))

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "hello", "context": {}, "locale": "zh-CN"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["answer_mode"] == "rule"
    assert payload["data"]["llm_used"] is False


def test_create_app_rate_limits_chat_requests_when_enabled() -> None:
    """v0.2.4: 请求级限流启用后，应保护 /v1/chat 并返回 429。"""
    config = AppConfig(
        redis=RedisConfig(url=None),
        concurrency=ConcurrencyConfig(mode="disabled"),
        rate_limit=RateLimitConfig(
            enabled=True,
            max_requests=2,
            window_seconds=60,
            protected_path_prefixes=["/v1/chat"],
        ),
        service_token="test-token",
        hmac_secret="test-secret",
    )
    client = TestClient(create_app(config=config))
    body = {"tenant_id": "tenant-a", "message": "hello", "context": {}, "locale": "zh-CN"}

    assert client.post("/v1/chat", json=body, headers=AUTH_HEADERS).status_code == 200
    assert client.post("/v1/chat", json=body, headers=AUTH_HEADERS).status_code == 200
    limited = client.post("/v1/chat", json=body, headers=AUTH_HEADERS)

    assert limited.status_code == 429
    assert limited.json()["detail"] == "Too many requests"


def test_create_app_does_not_mount_prometheus_metrics_by_default() -> None:
    """v0.2.4: Prometheus /metrics 默认关闭，避免本机开发意外暴露指标。"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedis()))

    response = client.get("/metrics", headers={"Authorization": "Bearer test-token"})

    assert response.status_code == 404


def test_create_app_mounts_prometheus_metrics_when_enabled() -> None:
    """v0.2.4: 启用 Prometheus 后，应暴露标准文本指标且不影响业务 metrics。"""
    config = _redis_queue_config().model_copy(
        update={"observability": ObservabilityConfig(prometheus_enabled=True)}
    )
    client = TestClient(create_app(config=config, redis=FakeRedis()))

    assert client.get("/health").status_code == 200
    concurrency_response = client.get("/v1/metrics/concurrency", headers=AUTH_HEADERS)
    metrics_response = client.get("/metrics", headers=AUTH_HEADERS)

    assert concurrency_response.status_code == 200
    assert metrics_response.status_code == 200
    assert metrics_response.headers["content-type"].startswith("text/plain")
    metrics_text = metrics_response.text
    assert "customer_service_http_requests_total" in metrics_text
    assert 'method="GET",path="/health",status_code="200"' in metrics_text
    assert "customer_service_http_request_duration_seconds_sum" in metrics_text


def test_create_app_does_not_add_trace_headers_by_default() -> None:
    """v0.2.4: trace 默认关闭，避免改变默认 HTTP 响应。"""
    client = TestClient(create_app(config=_redis_queue_config(), redis=FakeRedis()))

    response = client.get("/health")

    assert response.status_code == 200
    assert "x-trace-id" not in response.headers
    assert "traceparent" not in response.headers


def test_create_app_adds_trace_headers_when_enabled() -> None:
    """v0.2.4: 启用 trace 后，应生成可传播的 trace header 且不影响业务响应。"""
    config = _redis_queue_config().model_copy(
        update={"observability": ObservabilityConfig(trace_enabled=True)}
    )
    client = TestClient(create_app(config=config, redis=FakeRedis()))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    trace_id = response.headers["x-trace-id"]
    traceparent = response.headers["traceparent"]
    assert len(trace_id) == 32
    assert traceparent.startswith(f"00-{trace_id}-")


def test_create_app_reuses_incoming_traceparent_when_trace_enabled() -> None:
    """v0.2.4: 存在上游 traceparent 时应复用 trace_id，方便跨服务串联。"""
    config = _redis_queue_config().model_copy(
        update={"observability": ObservabilityConfig(trace_enabled=True)}
    )
    client = TestClient(create_app(config=config, redis=FakeRedis()))
    traceparent = "00-0123456789abcdef0123456789abcdef-0123456789abcdef-01"

    response = client.get("/health", headers={"traceparent": traceparent})

    assert response.status_code == 200
    assert response.headers["x-trace-id"] == "0123456789abcdef0123456789abcdef"
