"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M2 - API 认证基线
功能变化：
1. 新增 GET /v1/metrics/concurrency。
2. 返回全局队列长度、LLM 并发使用量、租户 LLM 使用量。
3. 反映实时并发状态，依赖 Redis 或内存数据。
4. v0.2.2: 接入认证 dependency (require_auth)。
"""

from __future__ import annotations

from typing import Protocol

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.customer_service.concurrency.limiters import ConcurrencySnapshot
from src.customer_service.security.context import require_auth


class QueueMetricsProvider(Protocol):
    """队列指标提供者接口。"""

    def queue_length(self) -> int:
        """返回当前队列长度。"""


class LimiterMetricsProvider(Protocol):
    """并发限制器指标提供者接口。"""

    def snapshot(self) -> ConcurrencySnapshot:
        """返回当前并发快照。"""


class ConcurrencyMetrics(BaseModel):
    """并发度指标数据。"""

    queue_length: int
    global_llm_in_use: int
    tenant_llm_in_use: dict[str, int] = Field(default_factory=dict)


class ConcurrencyMetricsResponse(BaseModel):
    """并发度 API 标准响应。"""

    success: bool = True
    data: ConcurrencyMetrics


def build_metrics_router(
    *,
    queue: QueueMetricsProvider,
    limiter: LimiterMetricsProvider,
) -> APIRouter:
    """构建并发度 API router，接入认证 dependency。"""
    router = APIRouter(
        prefix="/v1",
        tags=["metrics"],
        dependencies=[Depends(require_auth)],  # v0.2.2: 公开 API 默认需要认证
    )

    @router.get("/metrics/concurrency", response_model=ConcurrencyMetricsResponse)
    async def get_concurrency_metrics() -> ConcurrencyMetricsResponse:
        """获取当前队列和 LLM 并发度指标。"""
        snapshot = limiter.snapshot()
        return ConcurrencyMetricsResponse(
            data=ConcurrencyMetrics(
                queue_length=queue.queue_length(),
                global_llm_in_use=snapshot.global_llm_in_use,
                tenant_llm_in_use=snapshot.tenant_llm_in_use,
            )
        )

    return router
