"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M3 - 请求级限流接入
功能变化：
1. 新增进程内请求级限流 middleware。
2. 支持按路径前缀保护公开 API 和管理 API。
3. 默认可关闭，不替代 Redis LLM 并发限制器。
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
    """单个请求来源在一个窗口内的计数。"""

    window_started_at: float
    count: int


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    """轻量请求级限流 middleware，用于本机开发和单进程部署。"""

    def __init__(
        self,
        app: Any,
        *,
        max_requests: int,
        window_seconds: int,
        protected_path_prefixes: list[str],
        clock=None,
    ) -> None:
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.protected_path_prefixes = tuple(protected_path_prefixes)
        self.clock = clock or time.time
        self._buckets: dict[str, _RateBucket] = {}

    async def dispatch(self, request: Request, call_next):
        """检查请求是否超过限流阈值。"""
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
        return any(path.startswith(prefix) for prefix in self.protected_path_prefixes)

    @staticmethod
    def _rate_key(request: Request) -> str:
        client_host = request.client.host if request.client else "unknown"
        # 认证尚未执行时不能信任客户端自报 tenant；以来源和路由作为保守
        # 限制键，避免通过轮换 X-Tenant-Id 绕过限流。
        return f"{client_host}:{request.url.path}"
