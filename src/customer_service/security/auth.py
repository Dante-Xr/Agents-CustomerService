"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 4 - 安全与脱敏
功能变化：
1. 新增 bearer token 校验。
2. 新增 HMAC-SHA256 请求签名生成和校验。
3. 使用 constant-time compare 降低时序攻击风险。
4. v0.2.4: HMAC 校验支持可选时间窗，防止旧请求重放。
"""

from __future__ import annotations

import hashlib
import hmac
import time


def verify_bearer_token(authorization_header: str | None, expected_token: str) -> bool:
    """校验 Authorization: Bearer <token> 请求头。"""
    if not authorization_header or not expected_token:
        return False

    scheme, separator, token = authorization_header.partition(" ")
    if separator != " " or scheme.lower() != "bearer":
        return False

    return hmac.compare_digest(token.strip(), expected_token.strip())


def create_hmac_signature(
    body: bytes,
    timestamp: str,
    secret: str,
    *,
    method: str | None = None,
    path: str | None = None,
    query: str = "",
    tenant_id: str = "",
    nonce: str | None = None,
) -> str:
    """生成 HMAC-SHA256 签名。

    未传入 nonce 时保留旧的 ``timestamp.body`` 格式，供本地开发兼容；
    生产模式应传入 method/path/tenant/nonce 并由配置强制 nonce。
    """
    if nonce is None:
        payload = timestamp.encode("utf-8") + b"." + body
    else:
        canonical_parts = [
            method or "",
            path or "",
            query,
            tenant_id,
            timestamp,
            nonce,
            hashlib.sha256(body).hexdigest(),
        ]
        canonical = "\n".join(canonical_parts)
        payload = canonical.encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_hmac_signature(
    body: bytes,
    timestamp: str | None,
    signature: str | None,
    secret: str,
    *,
    now: int | None = None,
    max_age_seconds: int | None = None,
    method: str | None = None,
    path: str | None = None,
    query: str = "",
    tenant_id: str = "",
    nonce: str | None = None,
) -> bool:
    """校验请求体 HMAC 签名。"""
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

    expected_signature = create_hmac_signature(
        body,
        timestamp,
        secret,
        method=method,
        path=path,
        query=query,
        tenant_id=tenant_id,
        nonce=nonce,
    )
    return hmac.compare_digest(signature.strip(), expected_signature)


verify_hmac_signature.create_signature = create_hmac_signature  # type: ignore[attr-defined]
