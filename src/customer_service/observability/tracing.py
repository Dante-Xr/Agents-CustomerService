"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M5 - OpenTelemetry trace 接入
功能变化：
1. 新增轻量 trace middleware。
2. 支持生成和复用 W3C traceparent trace_id。
3. 在响应头中返回 X-Trace-Id 和 traceparent，便于日志和审计关联。
"""

from __future__ import annotations

import secrets
import string
from typing import Any

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

_HEX_DIGITS = set(string.hexdigits.lower())


class TraceContextMiddleware(BaseHTTPMiddleware):
    """为 HTTP 请求生成基础 trace 上下文。"""

    async def dispatch(self, request: Request, call_next):
        trace_id = _extract_trace_id(request.headers.get("traceparent")) or secrets.token_hex(16)
        span_id = secrets.token_hex(8)
        traceparent = f"00-{trace_id}-{span_id}-01"
        request.state.trace_id = trace_id
        request.state.traceparent = traceparent

        response = await call_next(request)
        response.headers["X-Trace-Id"] = trace_id
        response.headers["traceparent"] = traceparent
        return response


def _extract_trace_id(traceparent: Any) -> str | None:
    if not isinstance(traceparent, str):
        return None
    parts = traceparent.split("-")
    if len(parts) != 4:
        return None
    version, trace_id, span_id, flags = parts
    if version != "00":
        return None
    if not _is_lower_hex(trace_id, 32) or trace_id == "0" * 32:
        return None
    if not _is_lower_hex(span_id, 16) or span_id == "0" * 16:
        return None
    if not _is_lower_hex(flags, 2):
        return None
    return trace_id


def _is_lower_hex(value: str, expected_length: int) -> bool:
    return len(value) == expected_length and all(char in _HEX_DIGITS for char in value)
