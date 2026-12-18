"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M4 - Prometheus 指标接入
功能变化：
1. 新增轻量 Prometheus 文本指标收集器。
2. 记录 HTTP 请求数、状态码和请求耗时。
3. 提供 /metrics 响应内容生成能力。
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware


@dataclass
class _DurationBucket:
    """单个 HTTP 标签组合下的耗时聚合。"""

    count: int = 0
    total_seconds: float = 0.0


class PrometheusMetricsRegistry:
    """进程内 Prometheus 指标注册表。"""

    def __init__(self) -> None:
        self._requests_total: defaultdict[tuple[str, str, str], int] = defaultdict(int)
        self._durations: defaultdict[tuple[str, str, str], _DurationBucket] = defaultdict(
            _DurationBucket
        )

    def observe_http_request(
        self,
        *,
        method: str,
        path: str,
        status_code: int,
        duration_seconds: float,
    ) -> None:
        """记录一次 HTTP 请求。"""
        labels = (method, path, str(status_code))
        self._requests_total[labels] += 1
        bucket = self._durations[labels]
        bucket.count += 1
        bucket.total_seconds += duration_seconds

    def render(self) -> str:
        """生成 Prometheus text exposition format。"""
        lines = [
            "# HELP customer_service_http_requests_total Total HTTP requests.",
            "# TYPE customer_service_http_requests_total counter",
        ]
        for labels, value in sorted(self._requests_total.items()):
            lines.append(
                f"customer_service_http_requests_total{_format_labels(labels)} {value}"
            )

        lines.extend(
            [
                "# HELP customer_service_http_request_duration_seconds HTTP request duration.",
                "# TYPE customer_service_http_request_duration_seconds summary",
            ]
        )
        for labels, bucket in sorted(self._durations.items()):
            formatted_labels = _format_labels(labels)
            lines.append(
                "customer_service_http_request_duration_seconds_count"
                f"{formatted_labels} {bucket.count}"
            )
            lines.append(
                "customer_service_http_request_duration_seconds_sum"
                f"{formatted_labels} {bucket.total_seconds:.6f}"
            )
        return "\n".join(lines) + "\n"


class PrometheusMetricsMiddleware(BaseHTTPMiddleware):
    """收集 HTTP 请求 Prometheus 指标的 middleware。"""

    def __init__(self, app: Any, *, registry: PrometheusMetricsRegistry) -> None:
        super().__init__(app)
        self.registry = registry

    async def dispatch(self, request: Request, call_next):
        started_at = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            route_path = getattr(route, "path", request.url.path)
            self.registry.observe_http_request(
                method=request.method,
                path=route_path,
                status_code=status_code,
                duration_seconds=time.perf_counter() - started_at,
            )


def _format_labels(labels: tuple[str, str, str]) -> str:
    method, path, status_code = labels
    return (
        "{"
        f'method="{_escape_label(method)}",'
        f'path="{_escape_label(path)}",'
        f'status_code="{_escape_label(status_code)}"'
        "}"
    )


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
