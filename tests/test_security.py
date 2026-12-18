"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M2 - API 认证基线 / M3 - SecurityContext + tenant 绑定
功能变化：
1. 新增未认证访问公开 API 返回 401 的测试。
2. 新增 tenant 不匹配返回 403 的测试。
3. 保留原有 bearer token、HMAC、脱敏测试。
"""

import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.core.config import AppConfig, ConcurrencyConfig, RedisConfig
from src.customer_service.security.auth import verify_bearer_token, verify_hmac_signature
from src.customer_service.security.field_policy import FieldPolicyError, validate_template_fields
from src.customer_service.security.redaction import redact_sensitive_text

# =================== 原有 v0.1.0 安全测试 ===================


def test_verify_bearer_token_accepts_expected_token() -> None:
    """服务间 bearer token 正确时应该通过认证。"""
    assert verify_bearer_token("Bearer service-token", "service-token") is True


@pytest.mark.parametrize("header", [None, "", "Bearer wrong", "Basic service-token"])
def test_verify_bearer_token_rejects_missing_or_wrong_token(header: str | None) -> None:
    """缺少或错误的 bearer token 应该被拒绝。"""
    assert verify_bearer_token(header, "service-token") is False


def test_verify_hmac_signature_accepts_valid_signature() -> None:
    """HMAC 签名正确时应该通过认证。"""
    body = b'{"message":"hello"}'
    timestamp = "1710000000"
    secret = "hmac-secret"
    signature = verify_hmac_signature.create_signature(body, timestamp, secret)

    assert verify_hmac_signature(body, timestamp, signature, secret) is True


def test_verify_hmac_signature_rejects_wrong_signature() -> None:
    """HMAC 签名错误时应该被拒绝。"""
    assert verify_hmac_signature(b"{}", "1710000000", "bad-signature", "hmac-secret") is False


def test_verify_hmac_signature_rejects_timestamp_outside_window() -> None:
    """v0.2.4: HMAC 时间戳超出允许窗口时应拒绝，防止旧请求重放。"""
    body = b'{"message":"hello"}'
    timestamp = "1000"
    secret = "hmac-secret"
    signature = verify_hmac_signature.create_signature(body, timestamp, secret)

    assert (
        verify_hmac_signature(
            body,
            timestamp,
            signature,
            secret,
            now=2000,
            max_age_seconds=300,
        )
        is False
    )


def test_redact_sensitive_text_masks_common_customer_data() -> None:
    """脱敏模块应该遮罩常见客服敏感信息。"""
    text = (
        "邮箱 alice@example.com，手机号 13812345678，地址 广东省深圳市南山区科技园，"
        "支付流水 pay_1234567890abcdef，API key sk-live-abcdef123456。"
    )

    redacted = redact_sensitive_text(text)

    assert "alice@example.com" not in redacted
    assert "13812345678" not in redacted
    assert "广东省深圳市南山区科技园" not in redacted
    assert "pay_1234567890abcdef" not in redacted
    assert "sk-live-abcdef123456" not in redacted
    assert "[EMAIL]" in redacted
    assert "[PHONE]" in redacted
    assert "[ADDRESS]" in redacted
    assert "[PAYMENT_ID]" in redacted
    assert "[API_KEY]" in redacted


def test_credential_detection_handles_nested_values_and_opaque_references() -> None:
    """识别常见凭据字段和令牌文本，不把普通授权引用一律当作凭据。"""
    from src.customer_service.security.credentials import contains_credentials

    assert contains_credentials({"items": [{"client-secret": "do-not-store"}]})
    assert contains_credentials("Bearer abcdefghijklmnop")
    assert not contains_credentials({"authorization_ref": "ref-123", "order_id": "order-1"})


def test_validate_template_fields_rejects_denylist_fields() -> None:
    """模板引用 denylist 字段时应该发布失败。"""
    with pytest.raises(FieldPolicyError, match="api_key"):
        validate_template_fields(
            used_fields={"tenant_id", "order_id", "api_key"},
            allowlist_fields={"tenant_id", "order_id"},
            denylist_fields={"api_key", "password"},
        )


def test_validate_template_fields_rejects_fields_outside_allowlist() -> None:
    """模板引用非 allowlist 字段时应该发布失败。"""
    with pytest.raises(FieldPolicyError, match="user_email"):
        validate_template_fields(
            used_fields={"tenant_id", "user_email"},
            allowlist_fields={"tenant_id", "order_id"},
            denylist_fields={"api_key", "password"},
        )


# =================== v0.2.2 API 认证测试 ===================


def _make_full_app() -> FastAPI:
    """构建包含所有公开 API 路由的测试应用。"""
    config = AppConfig(
        redis=RedisConfig(url=None),
        concurrency=ConcurrencyConfig(mode="disabled"),
        service_token="test-service-token",
        hmac_secret="test-hmac-secret",
    )

    from src.customer_service.api.chat import build_chat_router
    from src.customer_service.api.metrics import build_metrics_router
    from src.customer_service.api.tasks import build_tasks_router
    from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
    from src.customer_service.service.customer_agent import CustomerAgent

    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=5,
        max_tenant_llm_concurrency=3,
        token_ttl_seconds=60,
    )

    app = FastAPI(title="Test App")
    app.state.service_token = config.service_token
    app.state.hmac_secret = config.hmac_secret

    agent = CustomerAgent()
    app.include_router(build_chat_router(agent))
    app.include_router(build_tasks_router(store=store))
    app.include_router(build_metrics_router(queue=queue, limiter=limiter))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/live")
    def live():
        return {"alive": True}

    @app.get("/ready")
    def ready():
        return {"ready": "true"}

    return app


@pytest.fixture
def auth_client() -> TestClient:
    """创建带有完整公开 API 路由的 test client。"""
    return TestClient(_make_full_app())


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """携带有效 Bearer Token 的请求头。"""
    return {"Authorization": "Bearer test-service-token"}


class TestAPIAuthentication:
    """v0.2.2: 公开 API 认证基线测试。"""

    def test_chat_api_returns_401_without_auth(self, auth_client: TestClient) -> None:
        """未认证访问 /v1/chat 应返回 401。"""
        body = {
            "tenant_id": "test-tenant",
            "message": "hello",
            "context": {},
            "locale": "zh-CN",
        }
        response = auth_client.post("/v1/chat", json=body)
        assert response.status_code == 401

    def test_chat_api_accepts_valid_bearer_token(
        self, auth_client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        """携带有效 Bearer Token 访问 /v1/chat 应成功（200 而非 401）。"""
        body = {
            "tenant_id": "test-tenant",
            "message": "hello",
            "context": {},
            "locale": "zh-CN",
        }
        response = auth_client.post("/v1/chat", json=body, headers=auth_headers)
        assert response.status_code == 200

    def test_chat_api_rejects_bearer_tenant_mismatch(
        self, auth_client: TestClient, auth_headers: dict[str, str]
    ) -> None:
        """v0.2.4: 认证上下文 tenant 与请求体 tenant 不一致时应拒绝。"""
        body = {
            "tenant_id": "tenant-body",
            "message": "hello",
            "context": {},
            "locale": "zh-CN",
        }
        headers = {**auth_headers, "X-Tenant-Id": "tenant-auth"}

        response = auth_client.post("/v1/chat", json=body, headers=headers)

        assert response.status_code == 403

    def test_tasks_api_returns_401_without_auth(self, auth_client: TestClient) -> None:
        """未认证访问 /v1/tasks/{task_id} 应返回 401。"""
        response = auth_client.get("/v1/tasks/some-task?tenant_id=test-tenant")
        assert response.status_code == 401

    def test_metrics_api_returns_401_without_auth(self, auth_client: TestClient) -> None:
        """未认证访问 /v1/metrics/concurrency 应返回 401。"""
        response = auth_client.get("/v1/metrics/concurrency")
        assert response.status_code == 401

    def test_health_endpoint_skips_auth(self, auth_client: TestClient) -> None:
        """非公开 API（如 /health）应跳过认证检查。"""
        response = auth_client.get("/health")
        assert response.status_code == 200

    def test_chat_api_rejects_stale_hmac_timestamp(self, auth_client: TestClient) -> None:
        """v0.2.4: HMAC 签名正确但时间戳过旧时，公开 API 应返回 401。"""
        body = json.dumps(
            {
                "tenant_id": "test-tenant",
                "message": "hello",
                "context": {},
                "locale": "zh-CN",
            },
            separators=(",", ":"),
        ).encode("utf-8")
        timestamp = "1000"
        signature = verify_hmac_signature.create_signature(
            body,
            timestamp,
            "test-hmac-secret",
        )

        response = auth_client.post(
            "/v1/chat",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Timestamp": timestamp,
                "X-Signature": signature,
            },
        )

        assert response.status_code == 401

    def test_chat_api_rejects_replayed_hmac_signature(self, auth_client: TestClient) -> None:
        """v0.2.4: 同一个有效 HMAC 签名重复使用时，第二次请求应被拒绝。"""
        body = json.dumps(
            {
                "tenant_id": "test-tenant",
                "message": "hello",
                "context": {},
                "locale": "zh-CN",
            },
            separators=(",", ":"),
        ).encode("utf-8")
        timestamp = str(int(time.time()))
        signature = verify_hmac_signature.create_signature(
            body,
            timestamp,
            "test-hmac-secret",
        )
        headers = {
            "Content-Type": "application/json",
            "X-Timestamp": timestamp,
            "X-Signature": signature,
        }

        first = auth_client.post("/v1/chat", content=body, headers=headers)
        second = auth_client.post("/v1/chat", content=body, headers=headers)

        assert first.status_code == 200
        assert second.status_code == 401

    def test_live_endpoint_skips_auth(self, auth_client: TestClient) -> None:
        """非公开 API（如 /live）应跳过认证检查。"""
        response = auth_client.get("/live")
        assert response.status_code == 200

    def test_ready_endpoint_skips_auth(self, auth_client: TestClient) -> None:
        """非公开 API（如 /ready）应跳过认证检查。"""
        response = auth_client.get("/ready")
        # ready 可能返回 200 或 503，但不应返回 401
        assert response.status_code != 401


def test_hmac_signature_binds_method_path_query_tenant_and_nonce() -> None:
    """生产 HMAC 签名必须不能被改写到其他请求身份。"""
    body = b'{"tenant_id":"tenant-a"}'
    timestamp = "1700000000"
    signature = verify_hmac_signature.create_signature(
        body,
        timestamp,
        "secret",
        method="POST",
        path="/v1/chat",
        query="",
        tenant_id="tenant-a",
        nonce="nonce-1",
    )

    assert verify_hmac_signature(
        body,
        timestamp,
        signature,
        "secret",
        now=1700000000,
        max_age_seconds=300,
        method="POST",
        path="/v1/chat",
        tenant_id="tenant-a",
        nonce="nonce-1",
    )
    assert not verify_hmac_signature(
        body,
        timestamp,
        signature,
        "secret",
        now=1700000000,
        max_age_seconds=300,
        method="GET",
        path="/v1/tasks/task-1",
        tenant_id="tenant-b",
        nonce="nonce-1",
    )
