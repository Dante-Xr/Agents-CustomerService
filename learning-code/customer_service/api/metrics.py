"""
开发日期：2026-06-02
版本号：v0.2.3
关联任务：v0.2.2 M2 - API 认证基线 / v0.2.3 M8 - 可观测性增强
功能变化：
1. 新增 GET /v1/metrics/concurrency。
2. 返回全局队列长度、LLM 并发使用量、租户 LLM 使用量。
3. 反映实时并发状态，依赖 Redis 或内存数据。
4. v0.2.2: 接入认证 dependency (require_auth)。
5. v0.2.3: 增加 worker 心跳状态，帮助判断队列是否有消费者在线。
6. v0.2.3: 增加 failed、timeout、retry、degraded 等运行期计数。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.customer_service.concurrency.heartbeat import WorkerHeartbeatStatus
from src.customer_service.concurrency.limiters import ConcurrencySnapshot
from src.customer_service.concurrency.runtime_metrics import RuntimeMetrics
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
    """并发度指标数据。

    学习说明：
    这个响应模型把“当前状态”和“累计事件”放在一起：
    - queue_length、global_llm_in_use 是当前状态；
    - runtime_metrics 是累计事件计数，例如失败、超时、降级次数。
    """

    queue_length: int
    global_llm_in_use: int
    tenant_llm_in_use: dict[str, int] = Field(default_factory=dict)
    worker_heartbeat: dict[str, object] | None = None
    runtime_metrics: dict[str, int] = Field(default_factory=dict)


class ConcurrencyMetricsResponse(BaseModel):
    """并发度 API 标准响应。"""

    success: bool = True
    data: ConcurrencyMetrics


def build_metrics_router(
    *,
    queue: QueueMetricsProvider,
    limiter: LimiterMetricsProvider,
    worker_heartbeat_reader: Callable[[], WorkerHeartbeatStatus] | None = None,
    runtime_metrics: RuntimeMetrics | None = None,
) -> APIRouter:
    """构建并发度 API router，接入认证 dependency。

    学习说明：
    worker_heartbeat_reader 和 runtime_metrics 都通过参数注入，
    这让 router 本身保持纯粹：它只负责组装 HTTP 响应，不直接创建 Redis。
    """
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
                worker_heartbeat=(
                    worker_heartbeat_reader().as_dict()
                    if worker_heartbeat_reader is not None
                    else None
                ),
                runtime_metrics=runtime_metrics.snapshot() if runtime_metrics is not None else {},
            )
        )

    return router
