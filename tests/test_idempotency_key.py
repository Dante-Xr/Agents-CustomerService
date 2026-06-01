"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M4 - Redis idempotency key 安全化
功能变化：
1. 测试 hash 化幂等键生成，验证 key 不含 PII。
2. 测试幂等复用行为。
"""

from src.customer_service.security.idempotency import (
    idempotency_key_contains_pii,
    make_idempotency_key,
    make_redis_idempotency_redis_key,
)


class TestIdempotencyKeyHash:
    """幂等键 hash 化测试。"""

    def test_idempotency_key_is_64_char_hex(self) -> None:
        """幂等键应为 64 位 hex digest。"""
        key = make_idempotency_key(
            tenant_id="tenant-a",
            message="请介绍一下品牌故事",
            locale="zh-CN",
        )
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    def test_idempotency_key_does_not_contain_original_message(self) -> None:
        """幂等键不应包含原始用户消息。"""
        message = "请介绍一下品牌故事和售后政策"
        key = make_idempotency_key(
            tenant_id="tenant-a",
            message=message,
            locale="zh-CN",
        )
        assert "品牌故事" not in key
        assert "售后政策" not in key
        assert message not in key

    def test_idempotency_key_does_not_contain_pii(self) -> None:
        """幂等键不应包含邮箱、手机号、订单号等 PII。"""
        key = make_idempotency_key(
            tenant_id="tenant-a",
            message="我的邮箱是 alice@example.com，手机号 13812345678，订单号 ORD-12345",
            locale="zh-CN",
        )
        assert idempotency_key_contains_pii(key) is False
        assert "alice" not in key
        assert "13812345678" not in key
        assert "ORD" not in key.lower()
        assert "@" not in key

    def test_same_input_produces_same_key(self) -> None:
        """相同输入应产生一致的 hash（幂等性）。"""
        key1 = make_idempotency_key(
            tenant_id="tenant-a",
            message="hello",
            locale="zh-CN",
        )
        key2 = make_idempotency_key(
            tenant_id="tenant-a",
            message="hello",
            locale="zh-CN",
        )
        assert key1 == key2

    def test_different_message_produces_different_key(self) -> None:
        """不同消息应产生不同的 hash。"""
        key1 = make_idempotency_key(tenant_id="tenant-a", message="hello", locale="zh-CN")
        key2 = make_idempotency_key(tenant_id="tenant-a", message="world", locale="zh-CN")
        assert key1 != key2

    def test_different_tenant_produces_different_key(self) -> None:
        """不同租户相同消息应产生不同的 hash。"""
        key1 = make_idempotency_key(tenant_id="tenant-a", message="hello", locale="zh-CN")
        key2 = make_idempotency_key(tenant_id="tenant-b", message="hello", locale="zh-CN")
        assert key1 != key2

    def test_redis_key_prefix_does_not_contain_message(self) -> None:
        """Redis 幂等键的完整 key 不应包含原始消息。"""
        hash_key = make_idempotency_key(tenant_id="tenant-a", message="hello", locale="zh-CN")
        redis_key = make_redis_idempotency_redis_key("tenant-a", hash_key)
        assert "hello" not in redis_key
        assert redis_key.startswith("cs:idempotency:tenant-a:")

    def test_key_detect_pii_in_plaintext(self) -> None:
        """检测函数应能识别明文 key 包含 PII。"""
        assert idempotency_key_contains_pii("tenant-a:我的邮箱:alice@example.com") is True
        assert idempotency_key_contains_pii("short") is True
        assert idempotency_key_contains_pii("not-hex") is True
