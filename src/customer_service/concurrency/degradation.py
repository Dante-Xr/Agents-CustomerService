"""
?????2026-05-31
????v0.2.0
??????? 23 - ?? Redis ???????
?????
1. ?? DegradationPolicy????? Redis ??????????
2. ????????????????????????
3. ?? metric_tags?????????? degraded ???
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.customer_service.concurrency.redis_client import RedisHealth, RedisHealthStatus


class DegradationAction(StrEnum):
    """Redis ???????????"""

    ALLOW_DIRECT_REPLY = "allow_direct_reply"
    ALLOW_QUEUE = "allow_queue"
    REJECT_SLOW_TASK = "reject_slow_task"


@dataclass(frozen=True)
class DegradationDecision:
    """???????"""

    action: DegradationAction
    degraded: bool
    redis_status: str
    fallback_answer: str | None = None
    retry_after_seconds: int | None = None

    @property
    def metric_tags(self) -> dict[str, str]:
        """?????????????????"""
        return {
            "degraded": str(self.degraded).lower(),
            "redis_status": self.redis_status,
            "degradation_action": self.action.value,
        }


class DegradationPolicy:
    """Redis ??????????????"""

    def __init__(
        self,
        *,
        fallback_answer: str = "???????????????????????????",
        retry_after_seconds: int = 2,
    ) -> None:
        self.fallback_answer = fallback_answer
        self.retry_after_seconds = retry_after_seconds

    def decide(self, *, redis_health: RedisHealth, llm_required: bool) -> DegradationDecision:
        """?? Redis ????????????????"""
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
