"""
?????2026-05-31
????v0.2.0
??????? 23 - ?? Redis ???????
?????
1. ?? Redis ???????????????
2. ?? Redis ???? LLM ????? fallback/rejected ????
3. ?? degraded ???????
"""

from src.customer_service.concurrency.degradation import (
    DegradationAction,
    DegradationPolicy,
)
from src.customer_service.concurrency.redis_client import RedisHealth, RedisHealthStatus


def test_degradation_allows_rule_reply_when_redis_is_unavailable() -> None:
    """Redis ?????????????????"""
    policy = DegradationPolicy()

    decision = policy.decide(
        redis_health=RedisHealth(RedisHealthStatus.UNAVAILABLE, "connection refused"),
        llm_required=False,
    )

    assert decision.action == DegradationAction.ALLOW_DIRECT_REPLY
    assert decision.degraded is True
    assert decision.fallback_answer is None


def test_degradation_rejects_llm_task_when_redis_is_unavailable() -> None:
    """Redis ??????? LLM ????????? fallback/rejected?"""
    policy = DegradationPolicy()

    decision = policy.decide(
        redis_health=RedisHealth(RedisHealthStatus.UNAVAILABLE, "connection refused"),
        llm_required=True,
    )

    assert decision.action == DegradationAction.REJECT_SLOW_TASK
    assert decision.degraded is True
    assert decision.retry_after_seconds == 2
    assert decision.fallback_answer == "系统暂时繁忙，请稍后重试或联系人工客服。"


def test_degradation_allows_queue_when_redis_is_available() -> None:
    """Redis ?????? LLM ???????????"""
    policy = DegradationPolicy()

    decision = policy.decide(
        redis_health=RedisHealth(RedisHealthStatus.AVAILABLE, "ok"),
        llm_required=True,
    )

    assert decision.action == DegradationAction.ALLOW_QUEUE
    assert decision.degraded is False


def test_degradation_metric_tags_include_redis_status_and_degraded_flag() -> None:
    """????????????????? metrics ?? degraded ???"""
    policy = DegradationPolicy()
    decision = policy.decide(
        redis_health=RedisHealth(RedisHealthStatus.DISABLED, "redis url is not configured"),
        llm_required=True,
    )

    assert decision.metric_tags == {
        "degraded": "true",
        "redis_status": "disabled",
        "degradation_action": "reject_slow_task",
    }
