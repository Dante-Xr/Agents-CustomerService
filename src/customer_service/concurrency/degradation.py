"""
开发日期：2026-05-31
版本号：v0.2.0
关联任务：阶段 23 Redis 不可用时的降级策略
功能变化：
1. 根据 Redis 健康状态选择直接回复、入队或降级。
2. 无法入队的慢任务返回可读的安全提示及重试间隔。
3. 提供不包含请求内容的降级指标标签。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.customer_service.concurrency.redis_client import RedisHealth, RedisHealthStatus


class DegradationAction(StrEnum):
    """Redis 不同健康状态下的处理动作。"""

    ALLOW_DIRECT_REPLY = "allow_direct_reply"
    ALLOW_QUEUE = "allow_queue"
    REJECT_SLOW_TASK = "reject_slow_task"


@dataclass(frozen=True)
class DegradationDecision:
    """单次降级决策及其指标标签。"""

    action: DegradationAction
    degraded: bool
    redis_status: str
    fallback_answer: str | None = None
    retry_after_seconds: int | None = None

    @property
    def metric_tags(self) -> dict[str, str]:
        """返回记录降级状态所需的标签。"""
        return {
            "degraded": str(self.degraded).lower(),
            "redis_status": self.redis_status,
            "degradation_action": self.action.value,
        }


class DegradationPolicy:
    """根据 Redis 状态和任务类型决定是否降级。"""

    def __init__(
        self,
        *,
        fallback_answer: str = "系统暂时繁忙，请稍后重试或联系人工客服。",
        retry_after_seconds: int = 2,
    ) -> None:
        self.fallback_answer = fallback_answer
        self.retry_after_seconds = retry_after_seconds

    def decide(self, *, redis_health: RedisHealth, llm_required: bool) -> DegradationDecision:
        """允许规则回复，Redis 不可用时拒绝需要入队的慢任务。"""
        degraded = redis_health.status != RedisHealthStatus.AVAILABLE
        if not degraded:
            return DegradationDecision(
                action=DegradationAction.ALLOW_QUEUE,
                degraded=False,
                redis_status=redis_health.status.value,
            )

        if not llm_required:
            return DegradationDecision(
                action=DegradationAction.ALLOW_DIRECT_REPLY,
                degraded=True,
                redis_status=redis_health.status.value,
            )

        return DegradationDecision(
            action=DegradationAction.REJECT_SLOW_TASK,
            degraded=True,
            redis_status=redis_health.status.value,
            fallback_answer=self.fallback_answer,
            retry_after_seconds=self.retry_after_seconds,
        )
