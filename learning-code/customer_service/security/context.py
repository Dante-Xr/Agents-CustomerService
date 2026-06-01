"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M2 - API 认证基线 / M3 - SecurityContext + tenant 绑定

【学习要点】
1. SecurityContext 是 FastAPI 中常用的一种模式：通过 dependency 将认证信息
   封装为一个不可变的数据对象，注入到路由处理函数中。
2. require_auth 是一个 async dependency 函数，FastAPI 会在调用路由处理函数
   之前自动调用它。如果它抛出 HTTPException，路由处理函数不会被执行。
3. 公开 API 列表 _PUBLIC_API_PREFIXES 用于判断哪些路由需要认证，/health、
   /live、/ready 等运维端点和 /docs 不需要认证。
4. Bearer Token 认证是最简单的服务间认证方式，适合 API-to-API 调用。
   HMAC 签名认证适合需要防篡改和防重放的场景。
5. 认证失败时不应泄露具体原因（如 "token is wrong"），统一返回 401 即可，
   避免给攻击者提供信息。

【Python / FastAPI 知识点】
- Request.url.path: 获取当前请求的 URL 路径。
- Header(...): FastAPI 的 Header 参数声明，从 HTTP 请求头中提取值。
- Depends(): FastAPI 的依赖注入核心，可以将认证、数据库连接等注入路由。
- dataclass(frozen=True): 创建不可变数据类，适合作为安全上下文传递。
- HTTPException(status_code=401): 返回 HTTP 401 Unauthorized 响应。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import Header, HTTPException, Request
from src.customer_service.security.auth import verify_bearer_token


@dataclass(frozen=True)
class SecurityContext:
    """认证上下文，由认证 dependency 解析后注入到路由处理函数。

    字段说明：
    - tenant_id: 从认证凭据中解析出的租户标识（M3 中用于校验请求体的 tenant）。
    - subject: 认证主体标识，如 service-account、user-id。
    - roles: 角色列表，如 ["admin", "service"]，为后续 RBAC 扩展预留。
    - auth_scheme: 使用的认证方式，如 "bearer_token"、"hmac"、"none"。
    """

    tenant_id: str
    subject: str = "anonymous"
    roles: list[str] = field(default_factory=list)
    auth_scheme: str = "none"


# 公开 API 路径前缀列表 — 只有匹配这些前缀的请求才需要认证
_PUBLIC_API_PREFIXES = (
    "/v1/chat",
    "/v1/tasks/",
    "/v1/metrics/concurrency",
)


def _is_public_api(path: str) -> bool:
    """判断请求路径是否为需要认证的公开 API。"""
    return any(path.startswith(prefix) for prefix in _PUBLIC_API_PREFIXES)


async def require_auth(
    request: Request,
    authorization: str | None = Header(default=None, description="Bearer <token>"),
    x_signature: str | None = Header(default=None, alias="X-Signature"),
    x_timestamp: str | None = Header(default=None, alias="X-Timestamp"),
) -> SecurityContext:
    """FastAPI dependency：校验请求认证状态并返回 SecurityContext。

    工作流程：
    1. 如果是 /health、/live、/ready 等非公开 API，跳过认证。
    2. 尝试 Bearer Token 认证：从 Authorization 头提取 token 并校验。
    3. 如果 Bearer Token 失败，尝试 HMAC 签名认证。
    4. 所有认证方式都失败时，返回 401。

    安全注意：
    - 认证失败不泄露 token、签名内容或内部配置。
    - 使用 constant-time compare（verify_bearer_token 内部）防时序攻击。
    """
    # 非公开 API（如 /health、/live、/ready）跳过认证
    if not _is_public_api(request.url.path):
        return SecurityContext(tenant_id="", subject="internal", auth_scheme="none")

    # ========== 方式一：Bearer Token 认证 ==========
    # 从 app.state 读取 token 配置
    service_token = ""
    try:
        service_token = request.app.state.service_token
    except (AttributeError, LookupError):
        pass

    if authorization and service_token:
        if verify_bearer_token(authorization, service_token):
            # 认证通过，tenant_id 由后续路由内部通过 M3 逻辑校验
            return SecurityContext(
                tenant_id="",  # 由路由后续校验
                subject="service-account",
                roles=["service"],
                auth_scheme="bearer_token",
            )

    # ========== 方式二：HMAC 签名认证 ==========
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

        if hmac_secret and verify_hmac_signature(body, x_timestamp, x_signature, hmac_secret):
            return SecurityContext(
                tenant_id="",
                subject="hmac-verified",
                roles=["service"],
                auth_scheme="hmac",
            )

    # 所有认证方式均失败 — 返回 401
    raise HTTPException(
        status_code=401,
        detail="Unauthorized",
        headers={"WWW-Authenticate": "Bearer"},
    )
