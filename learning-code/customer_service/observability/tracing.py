"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M5 - OpenTelemetry trace 接入
功能变化：
1. 新增基础 trace middleware 的学习镜像。
2. 解释 W3C traceparent、trace_id、span_id 的作用。
3. 为后续接入 OpenTelemetry SDK、collector 和 exporter 预留边界。
"""

from __future__ import annotations

import secrets
import string
from typing import Any

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

_HEX_DIGITS = set(string.hexdigits.lower())


class TraceContextMiddleware(BaseHTTPMiddleware):
    """
    为 HTTP 请求生成基础 trace 上下文。

    学习说明：
    OpenTelemetry 的核心价值是把一次请求在多个服务、多个组件之间的执行链路串起来。
    本阶段先不接入 collector，也不向外发送 trace 数据，而是先实现最小可传播上下文：
    - 如果请求带 traceparent，就复用上游 trace_id；
    - 如果没有，就生成新的 trace_id；
    - 每次请求生成新的 span_id；
    - 把 trace_id 写入响应头，方便日志和审计记录关联。

    后续真正接入 OpenTelemetry SDK 时，可以把这里的边界替换为标准 instrumentation。
    """

    async def dispatch(self, request: Request, call_next):
        """
        包裹一次 HTTP 请求并写入 trace 响应头。

        参数：
            request: FastAPI/Starlette 请求对象。
            call_next: 调用后续 middleware 和业务路由的函数。

        返回：
            带 X-Trace-Id 和 traceparent 响应头的响应对象。
        """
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
    """
    从 W3C traceparent header 中提取 trace_id。

    traceparent 格式：
        00-<32位trace_id>-<16位span_id>-<2位flags>

    学习说明：
    复用上游 trace_id 可以把宿主站、CustomerService、Redis/worker/LLM 后续链路串到一起。
    本函数只接受合法且非全 0 的 trace_id/span_id，避免把错误 header 继续传播。
    """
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
    """
    判断字符串是否为指定长度的十六进制小写字符串。

    调试建议：
    如果传入 traceparent 后没有复用 trace_id，先检查长度、是否小写、是否包含非
    十六进制字符，以及 trace_id/span_id 是否为全 0。
    """
    return len(value) == expected_length and all(char in _HEX_DIGITS for char in value)
