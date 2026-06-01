"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M4 - Redis idempotency key 安全化
功能变化：
1. 新增 idempotency.py，提供 SHA-256 hash 化的幂等键生成。
2. 幂等键输入使用规范化 JSON，输出为 64 位 hex digest。
3. Redis key 不出现原始 message、邮箱、手机号、订单号、token 等 PII。
"""

from __future__ import annotations

import hashlib
import json


def make_idempotency_key(
    *,
    tenant_id: str,
    message: str,
    locale: str,
    extra_fields: dict[str, str] | None = None,
) -> str:
    """生成安全化的幂等键。

    输入使用规范化 JSON 序列化（按键排序，ensure_ascii=True），
    输出为 SHA-256 的 64 位 hex digest。

    注意：
    - 原始 message 不会出现在 Redis key 中。
    - HMAC 版本可通过 hmac_secret 参数启用（后续扩展）。
    """
    payload = {
        "t": tenant_id,
        "m": message,
        "l": locale,
    }
    if extra_fields:
        payload.update(extra_fields)

    # 按键排序，确保相同语义产生一致 hash
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def make_redis_idempotency_redis_key(tenant_id: str, idempotency_key: str) -> str:
    """生成 Redis 中存储幂等映射的 key。

    key 格式：cs:idempotency:{tenant_id}:{sha256_hex}
    不包含原始消息内容。
    """
    return f"cs:idempotency:{tenant_id}:{idempotency_key}"


def idempotency_key_contains_pii(key: str) -> bool:
    """检查 hash 化的幂等键是否可能泄露 PII。

    hash 化后的 key 应为 64 位 hex 字符串，不应包含任何可读文本。
    """
    if len(key) != 64:
        return True
    # hex digest 只包含 0-9 a-f
    if not all(c in "0123456789abcdef" for c in key):
        return True
    return False
