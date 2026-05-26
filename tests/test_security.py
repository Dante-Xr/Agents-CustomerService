"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 4 - 安全与脱敏
功能变化：
1. 新增 bearer token 验证测试。
2. 新增 HMAC 请求签名验证测试。
3. 新增邮箱、手机号、地址、支付流水、API key 脱敏测试。
4. 新增模板 denylist 字段发布校验测试。
"""

import pytest

from src.customer_service.security.auth import verify_bearer_token, verify_hmac_signature
from src.customer_service.security.field_policy import FieldPolicyError, validate_template_fields
from src.customer_service.security.redaction import redact_sensitive_text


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