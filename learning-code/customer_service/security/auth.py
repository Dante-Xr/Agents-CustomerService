"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 4 - 安全与脱敏
功能变化：
1. 新增 bearer token 校验学习镜像。
2. 新增 HMAC-SHA256 请求签名学习镜像。
3. 解释 constant-time compare 的安全意义。
4. v0.2.4: HMAC 校验支持可选时间窗，防止旧请求重放。

学习说明：
服务间认证用于确认请求确实来自宿主站服务，而不是浏览器客户端直接伪造。
Bearer token 适合做基础身份校验，HMAC 签名适合确认请求体没有被篡改。
"""

from __future__ import annotations

import hashlib
import hmac
import time


def verify_bearer_token(authorization_header: str | None, expected_token: str) -> bool:
    """
    校验 Authorization: Bearer <token> 请求头。

    参数：
        authorization_header: HTTP Authorization 请求头，例如 Bearer service-token。
        expected_token: 服务端配置中的预期 token。

    返回：
        bool：认证通过返回 True，否则返回 False。

    调试建议：
        如果一直失败，先检查请求头是否以 Bearer 开头，再检查 token 两侧是否有空格。
    """
    if not authorization_header or not expected_token:
        return False

    scheme, separator, token = authorization_header.partition(" ")
    if separator != " " or scheme.lower() != "bearer":
        return False

    return hmac.compare_digest(token.strip(), expected_token.strip())


def create_hmac_signature(body: bytes, timestamp: str, secret: str) -> str:
    """
    为请求体和时间戳生成 HMAC-SHA256 签名。

    学习说明：
    HMAC 会把 secret、timestamp、body 一起参与计算。
    如果请求体被改动，计算出的签名就不同。
    """
    payload = timestamp.encode("utf-8") + b"." + body
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_hmac_signature(
    body: bytes,
    timestamp: str | None,
    signature: str | None,
    secret: str,
    *,
    now: int | None = None,
    max_age_seconds: int | None = None,
) -> bool:
    """
    校验请求体 HMAC 签名。

    参数：
        body: 原始请求体 bytes。
        timestamp: 请求时间戳字符串。
        signature: 请求方传来的签名。
        secret: 服务端共享密钥。
        now: 测试时可注入当前时间；生产默认使用 time.time()。
        max_age_seconds: 允许的时间窗口。None 表示只校验签名，不校验时间窗。

    返回：
        bool：签名正确返回 True，否则返回 False。

    学习说明：
        只校验签名不能阻止“拿到旧请求后重复发送”的重放攻击。
        加上时间窗后，旧请求即使签名正确，也会因为 timestamp 过期被拒绝。
    """
    if not timestamp or not signature or not secret:
        return False

    if max_age_seconds is not None:
        try:
            timestamp_seconds = int(timestamp)
        except ValueError:
            return False
        current_seconds = int(time.time()) if now is None else now
        if abs(current_seconds - timestamp_seconds) > max_age_seconds:
            return False

    expected_signature = create_hmac_signature(body, timestamp, secret)
    return hmac.compare_digest(signature.strip(), expected_signature)


verify_hmac_signature.create_signature = create_hmac_signature  # type: ignore[attr-defined]
