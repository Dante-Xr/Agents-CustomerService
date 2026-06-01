"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M4 - Redis idempotency key 安全化

【学习要点】
1. 幂等键（idempotency key）用于保证同一请求多次提交不会创建重复任务。
   v0.2.0 中使用明文拼接 "tenant_id:message:locale" 作为 key 存在风险：
   - 用户消息中包含邮箱、手机号等 PII 会直接暴露在 Redis key 中。
   - 明文 key 可能被 Redis 运维人员或日志系统泄露。

2. 解决方案：使用 SHA-256 hash 将输入规范化后输出为 64 位 hex digest。
   - 输入：规范化的 JSON（按键排序，确保相同语义产生一致 hash）。
   - 输出：只包含 0-9 a-f 的 64 字符 hex 字符串。
   - 结果：Redis key 中不出现任何可读文本，无法反推原始消息。

3. SHA-256 vs HMAC-SHA-256：
   - SHA-256：纯 hash，适合数据完整性校验，不需要密钥。
   - HMAC-SHA-256：带密钥的 hash，适合需要防伪造的场景。
   - v0.2.2 先用 SHA-256，后续可升级为 HMAC。

【Python 知识点】
- hashlib.sha256(): Python 标准库的 SHA-256 hash 函数。
- json.dumps(sort_keys=True): 按键排序序列化，确保相同数据产生一致输出。
- hexdigest(): 返回 hash 的十六进制字符串表示（64 字符）。
- ensure_ascii=True: 确保 JSON 输出为纯 ASCII，避免编码问题。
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
    """生成安全化的幂等键（64 位 SHA-256 hex digest）。

    工作流程：
    1. 将 tenant_id、message、locale 以及可选的 extra_fields 组装为字典。
    2. 使用 json.dumps(sort_keys=True) 规范化为稳定的字符串。
    3. 对规范化字符串计算 SHA-256 hash。
    4. 返回 hex digest（64 字符，只含 0-9 a-f）。

    安全保证：
    - 原始 message 不会出现在返回值中。
    - 无法从 hash 反推原始输入（单向性）。
    - 相同输入总是产生相同 hash（幂等性）。
    - 不同输入产生不同 hash（碰撞概率极低）。

    使用示例：
        >>> key = make_idempotency_key(
        ...     tenant_id="tenant-a",
        ...     message="请介绍一下品牌故事",
        ...     locale="zh-CN",
        ... )
        >>> len(key)
        64
        >>> "品牌故事" in key
        False
    """
    # 构建输入载荷
    payload = {
        "t": tenant_id,      # 缩写以减少 JSON 体积
        "m": message,
        "l": locale,
    }
    if extra_fields:
        payload.update(extra_fields)

    # 按键排序序列化，确保相同语义产生一致 hash
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True)
    # SHA-256 hash + hex digest
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def make_redis_idempotency_redis_key(tenant_id: str, idempotency_key: str) -> str:
    """生成 Redis 中存储幂等映射的完整 key。

    key 格式：cs:idempotency:{tenant_id}:{64位hex}
    不包含任何原始消息内容。

    使用示例：
        >>> hash_key = make_idempotency_key(tenant_id="t1", message="hello", locale="zh")
        >>> redis_key = make_redis_idempotency_redis_key("t1", hash_key)
        >>> redis_key.startswith("cs:idempotency:t1:")
        True
    """
    return f"cs:idempotency:{tenant_id}:{idempotency_key}"


def idempotency_key_contains_pii(key: str) -> bool:
    """检查一个幂等键是否可能包含 PII。

    安全化后的 key 应为：
    - 64 字符长度
    - 只包含 0-9 a-f

    如果 key 不符合这些条件，说明它可能包含明文信息。

    返回 True 表示 key 可能不安全（含 PII），False 表示安全。

    使用示例：
        >>> idempotency_key_contains_pii("tenant-a:alice@example.com:hello")
        True
        >>> idempotency_key_contains_pii("abc123...")  # 64-char hex
        False
    """
    # 长度检查：SHA-256 hex digest 固定 64 字符
    if len(key) != 64:
        return True
    # 字符集检查：hex digest 只包含 0-9 a-f
    if not all(c in "0123456789abcdef" for c in key):
        return True
    return False
