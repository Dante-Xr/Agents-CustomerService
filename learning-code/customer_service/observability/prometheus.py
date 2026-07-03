"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M4 - Prometheus 指标接入
功能变化：
1. 新增 Prometheus 文本指标收集器的学习镜像。
2. 解释 HTTP 请求数、状态码和耗时指标的采集方式。
3. 说明 /metrics 与 /v1/metrics/concurrency 的职责区别。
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
    """
    单个 HTTP 标签组合下的耗时聚合。

    学习说明：
    Prometheus summary 指标通常包含 count 和 sum：
    - count 表示观测次数；
    - sum 表示总耗时。

    Prometheus 抓取后可以用这两个值计算平均耗时，也可以在后续升级为 histogram。
    """

    count: int = 0
    total_seconds: float = 0.0


class PrometheusMetricsRegistry:
    """
    进程内 Prometheus 指标注册表。

    学习说明：
    Registry 负责保存指标数据，并把数据渲染成 Prometheus text exposition format。
    当前实现只依赖 Python 标准库，方便本机学习和测试。

    生产环境可替换为 prometheus-fastapi-instrumentator 或 prometheus_client。
    只要 /metrics 的语义保持一致，Prometheus 侧的抓取方式不需要改变。
    """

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
        """
        记录一次 HTTP 请求。

        参数：
            method: HTTP 方法，例如 GET、POST。
            path: 请求路径，例如 /health。
            status_code: 响应状态码，例如 200、429、500。
            duration_seconds: 请求处理耗时，单位为秒。
        """
        labels = (method, path, str(status_code))
        self._requests_total[labels] += 1
        bucket = self._durations[labels]
        bucket.count += 1
        bucket.total_seconds += duration_seconds

    def render(self) -> str:
        """
        生成 Prometheus 文本格式。

        调试建议：
        浏览器或 curl 访问 /metrics，应该能看到 HELP、TYPE 和指标行。
        如果只有 HELP/TYPE 没有具体指标，说明还没有任何请求被 middleware 记录。
        """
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
    """
    收集 HTTP 请求 Prometheus 指标的 middleware。

    学习说明：
    middleware 在请求前记录开始时间，在请求结束后记录状态码和耗时。
    finally 块可以保证即使路由抛出异常，也会尽量记录一次 500 指标。
    """

    def __init__(self, app: Any, *, registry: PrometheusMetricsRegistry) -> None:
        super().__init__(app)
        self.registry = registry

    async def dispatch(self, request: Request, call_next):
        """
        包裹一次 HTTP 请求并记录指标。

        注意：
        这里使用 request.url.path 作为 label，简单直观，但生产环境要避免把
        高基数字段放进 label。例如 /v1/tasks/{task_id} 如果直接记录真实 task_id，
        会产生大量不同 label。后续可改为路由模板路径。
        """
        started_at = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            self.registry.observe_http_request(
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_seconds=time.perf_counter() - started_at,
            )


def _format_labels(labels: tuple[str, str, str]) -> str:
    """
    把 Python tuple 转成 Prometheus label 字符串。

    示例：
        ("GET", "/health", "200")
        -> {method="GET",path="/health",status_code="200"}
    """
    method, path, status_code = labels
    return (
        "{"
        f'method="{_escape_label(method)}",'
        f'path="{_escape_label(path)}",'
        f'status_code="{_escape_label(status_code)}"'
        "}"
    )


def _escape_label(value: str) -> str:
    """
    转义 Prometheus label 值。

    学习说明：
    label 中的反斜杠、换行和双引号需要转义，否则 /metrics 文本可能无法被
    Prometheus 正确解析。
    """
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
