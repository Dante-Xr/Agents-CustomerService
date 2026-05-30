"""
?????2026-05-31
????v0.2.0
??????? 22 - ??????????????
?????
1. ?? GET /v1/metrics/concurrency?
2. ????????? LLM ??????? LLM ?????
3. ???????????????????? Redis ???
"""

from __future__ import annotations

from typing import Protocol

from fastapi import APIRouter
from pydantic import BaseModel, Field

from src.customer_service.concurrency.limiters import ConcurrencySnapshot


class QueueMetricsProvider(Protocol):
    """??????????????"""

    def queue_length(self) -> int:
        """????????"""


class LimiterMetricsProvider(Protocol):
    """???????????????"""

    def snapshot(self) -> ConcurrencySnapshot:
        """?????????"""


class ConcurrencyMetrics(BaseModel):
    """?????????"""

    queue_length: int
    global_llm_in_use: int
    tenant_llm_in_use: dict[str, int] = Field(default_factory=dict)


class ConcurrencyMetricsResponse(BaseModel):
    """???? API ?????"""

    success: bool = True
    data: ConcurrencyMetrics


def build_metrics_router(
    *,
    queue: QueueMetricsProvider,
    limiter: LimiterMetricsProvider,
) -> APIRouter:
    """?????? API router?"""
    router = APIRouter(prefix="/v1", tags=["metrics"])

    @router.get("/metrics/concurrency", response_model=ConcurrencyMetricsResponse)
    async def get_concurrency_metrics() -> ConcurrencyMetricsResponse:
        """??????? LLM ?????????"""
        snapshot = limiter.snapshot()
        return ConcurrencyMetricsResponse(
            data=ConcurrencyMetrics(
                queue_length=queue.queue_length(),
                global_llm_in_use=snapshot.global_llm_in_use,
                tenant_llm_in_use=snapshot.tenant_llm_in_use,
            )
        )

    return router
# 学习说明：v0.2.0 高并发结构
# 这个学习镜像文件用于理解运行版代码，不作为生产部署来源。
# async 表示 API 入口尽快返回；Redis 用于队列、状态、限流和结果共享。
# 队列用于削峰和背压；worker 用于执行 LLM 慢任务；限流用于保护全局和租户级并发。
# 调试建议：先跑对应 pytest，再看任务状态、队列长度、Redis 健康状态和 limiter snapshot。
