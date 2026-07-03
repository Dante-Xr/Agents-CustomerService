"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M3 - 请求级限流接入
功能变化：
1. 新增进程内请求级限流 middleware 的学习镜像。
2. 解释固定窗口计数、429 响应和 Retry-After 响应头。
3. 明确该实现适合本机开发和单进程部署，不替代 Redis 共享限流。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


@dataclass
class _RateBucket:
    """
    单个限流 key 在一个时间窗口内的计数桶。

    学习说明：
    dataclass 适合保存这种简单数据结构。这里有两个字段：
    - window_started_at：当前窗口开始时间，使用 time.time() 的秒级时间戳；
    - count：这个窗口内已经通过的请求数量。

    当 now - window_started_at 超过 window_seconds 时，表示旧窗口过期，
    可以重新创建一个 count=1 的新窗口。
    """

    window_started_at: float
    count: int


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    """
    轻量请求级限流 middleware，用于本机开发和单进程部署。

    学习说明：
    middleware 是 FastAPI/Starlette 的请求拦截层。请求进入路由函数之前会先
    经过 dispatch()。如果 dispatch() 直接返回响应，后续路由就不会执行。

    本实现使用“固定窗口计数”：
    1. 按请求来源、tenant 和路径生成 key；
    2. 每个 key 在 window_seconds 内最多允许 max_requests 次；
    3. 超过阈值后返回 HTTP 429。

    局限性：
    计数器存在当前 Python 进程内。如果用多个 uvicorn worker 或多台机器部署，
    每个进程都会有自己的计数器，无法形成全局限流。生产级多实例限流应改用
    Redis/slowapi 或 API Gateway。
    """

    def __init__(
        self,
        app: Any,
        *,
        max_requests: int,
        window_seconds: int,
        protected_path_prefixes: list[str],
        clock=None,
    ) -> None:
        """
        初始化限流 middleware。

        参数：
            app: Starlette/FastAPI 传入的下游应用。
            max_requests: 每个窗口允许通过的最大请求数。
            window_seconds: 窗口长度，单位为秒。
            protected_path_prefixes: 需要限流的路径前缀，例如 /v1/chat。
            clock: 可注入的时间函数，测试时可替换为固定时钟。
        """
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.protected_path_prefixes = tuple(protected_path_prefixes)
        self.clock = clock or time.time
        self._buckets: dict[str, _RateBucket] = {}

    async def dispatch(self, request: Request, call_next):
        """
        检查请求是否超过限流阈值。

        调试建议：
        - 如果预期被限流但没有返回 429，先检查配置中的 rate_limit.enabled；
        - 再检查 protected_path_prefixes 是否能匹配当前 request.url.path；
        - 最后检查请求是否使用了不同 tenant 或不同路径，因为限流 key 包含这些字段。
        """
        if not self._is_protected(request.url.path):
            return await call_next(request)

        key = self._rate_key(request)
        now = self.clock()
        bucket = self._buckets.get(key)
        if bucket is None or now - bucket.window_started_at >= self.window_seconds:
            self._buckets[key] = _RateBucket(window_started_at=now, count=1)
            return await call_next(request)

        if bucket.count >= self.max_requests:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests"},
                headers={"Retry-After": str(self.window_seconds)},
            )

        bucket.count += 1
        return await call_next(request)

    def _is_protected(self, path: str) -> bool:
        """
        判断当前路径是否需要限流。

        学习说明：
        使用 startswith 可以让 /v1/admin/ 同时覆盖 /v1/admin/config 等子路径。
        注意 /v1/admin 和 /v1/admin/ 是不同字符串，如果需要同时覆盖，应在配置中
        明确加入对应前缀或统一路由风格。
        """
        return any(path.startswith(prefix) for prefix in self.protected_path_prefixes)

    @staticmethod
    def _rate_key(request: Request) -> str:
        """
        生成限流 key。

        学习说明：
        key 使用 client_host + tenant_id + path 组合：
        - client_host：区分不同来源 IP；
        - tenant_id：避免一个租户的请求挤占另一个租户；
        - path：让 /v1/chat 和 /v1/admin/config 分开计数。

        生产环境如果有反向代理，需要确认 request.client.host 是否是真实客户端地址。
        若使用 X-Forwarded-For，应先在可信代理边界统一处理，避免用户伪造来源 IP。
        """
        client_host = request.client.host if request.client else "unknown"
        tenant_id = request.headers.get("X-Tenant-Id", "")
        return f"{client_host}:{tenant_id}:{request.url.path}"
