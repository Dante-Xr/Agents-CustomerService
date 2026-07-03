"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.2 M2 - API 认证基线 / v0.2.3 M1 - Admin 认证边界
功能变化：
1. 新增 SecurityContext 数据模型，包含 tenant_id、subject、roles、auth_scheme。
2. 新增 require_auth FastAPI dependency，统一校验公开 API 的认证状态。
3. 支持 Bearer Token 和 X-Signature 两种认证方式。
4. 未认证请求返回 401，tenant 不匹配返回 403。
5. 新增 require_admin_auth，管理 API 必须使用独立 Admin token。
6. v0.2.4: HMAC 认证默认校验 300 秒时间窗。
7. v0.2.4: HMAC 认证增加进程内签名重放缓存。
8. v0.2.4: 认证上下文支持从 X-Tenant-Id 读取 tenant。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from fastapi import Header, HTTPException, Request

from src.customer_service.security.auth import verify_bearer_token


@dataclass(frozen=True)
class SecurityContext:
    """认证上下文，由认证 dependency 解析后注入到路由处理函数。

    至少包含：
    - tenant_id: 从认证凭据中解析出的租户标识。
    - subject: 认证主体标识（如 service account、user id）。
    - roles: 角色列表（如 admin、service），为后续扩展预留。
    - auth_scheme: 使用的认证方式（bearer_token、hmac）。
    """

    tenant_id: str
    subject: str = "anonymous"
    roles: list[str] = field(default_factory=list)
    auth_scheme: str = "none"


# 公开 API 列表，用于认证检查
_PUBLIC_API_PREFIXES = (
    "/v1/chat",
    "/v1/tasks/",
    "/v1/metrics/concurrency",
)
DEFAULT_HMAC_MAX_AGE_SECONDS = 300


def _is_public_api(path: str) -> bool:
    """判断请求路径是否为需要认证的公开 API。"""
    return any(path.startswith(prefix) for prefix in _PUBLIC_API_PREFIXES)


async def require_auth(
    request: Request,
    authorization: str | None = Header(default=None, description="Bearer <token>"),
    x_signature: str | None = Header(default=None, alias="X-Signature"),
    x_timestamp: str | None = Header(default=None, alias="X-Timestamp"),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
) -> SecurityContext:
    """FastAPI dependency：校验请求认证状态并返回 SecurityContext。

    对于公开 API 路径，未认证请求返回 401。
    对于非公开 API 路径（如 /health），跳过认证。
    """
    # 非公开 API 跳过认证
    if not _is_public_api(request.url.path):
        return SecurityContext(tenant_id="", subject="internal", auth_scheme="none")

    # 尝试 Bearer Token 认证

    # 从 app.state 读取配置，若无则使用默认值
    service_token = ""
    try:
        service_token = request.app.state.service_token
    except (AttributeError, LookupError):
        pass

    if authorization and service_token:
        if verify_bearer_token(authorization, service_token):
            # 学习说明：
            # X-Tenant-Id 会进入 SecurityContext，路由再用它和请求体 tenant_id 比较。
            # 这样 tenant 不再只来自请求体，能发现“认证 tenant”和“业务 tenant”不一致。
            return SecurityContext(
                tenant_id=(x_tenant_id or "").strip(),
                subject="service-account",
                roles=["service"],
                auth_scheme="bearer_token",
            )

    # 尝试 HMAC 签名认证
    if x_signature and x_timestamp:
        from src.customer_service.security.auth import verify_hmac_signature

        try:
            body = await request.body()
        except Exception:
            body = b""

        try:
            hmac_secret = request.app.state.hmac_secret
        except (AttributeError, LookupError):
            hmac_secret = ""

        max_age_seconds = getattr(
            request.app.state,
            "hmac_max_age_seconds",
            DEFAULT_HMAC_MAX_AGE_SECONDS,
        )
        if hmac_secret and verify_hmac_signature(
            body,
            x_timestamp,
            x_signature,
            hmac_secret,
            max_age_seconds=max_age_seconds,
        ) and _accept_hmac_once(
            request=request,
            timestamp=x_timestamp,
            signature=x_signature,
            max_age_seconds=max_age_seconds,
        ):
            return SecurityContext(
                tenant_id=(x_tenant_id or "").strip(),
                subject="hmac-verified",
                roles=["service"],
                auth_scheme="hmac",
            )

    # 认证失败 — 不泄露 token、签名内容或内部配置
    raise HTTPException(
        status_code=401,
        detail="Unauthorized",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _accept_hmac_once(
    *,
    request: Request,
    timestamp: str,
    signature: str,
    max_age_seconds: int,
) -> bool:
    """在当前进程内接受一次 HMAC 签名，重复签名视为重放。

    学习说明：
    这是 v0.2.4 的最小防重放实现。它适合单进程学习和本地开发。
    生产多实例部署时，应把 replay cache 放到 Redis，并设置短 TTL。
    """
    cache = getattr(request.app.state, "hmac_replay_cache", None)
    if cache is None:
        cache = {}
        request.app.state.hmac_replay_cache = cache

    now = int(time.time())
    expired_keys = [key for key, expires_at in cache.items() if expires_at <= now]
    for key in expired_keys:
        cache.pop(key, None)

    replay_key = f"{timestamp}:{signature}"
    if replay_key in cache:
        return False

    cache[replay_key] = now + max_age_seconds
    return True


async def require_admin_auth(
    request: Request,
    authorization: str | None = Header(default=None, description="Bearer <admin-token>"),
) -> SecurityContext:
    """FastAPI dependency：校验管理控制台 Admin 认证。"""
    admin_token = getattr(request.app.state, "admin_token", "")
    service_token = getattr(request.app.state, "service_token", "")

    if authorization and admin_token and verify_bearer_token(authorization, admin_token):
        return SecurityContext(
            tenant_id="",
            subject="admin",
            roles=["admin"],
            auth_scheme="admin_bearer_token",
        )

    if authorization and service_token and verify_bearer_token(authorization, service_token):
        raise HTTPException(status_code=403, detail="Admin role required")

    raise HTTPException(
        status_code=401,
        detail="Unauthorized",
        headers={"WWW-Authenticate": "Bearer"},
    )
