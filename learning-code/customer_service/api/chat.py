"""
开发日期：2026-05-30
版本号：v0.2.3
关联任务：v0.2.2 M2 - API 认证基线 / M3 - tenant 绑定 / v0.2.3 M8 - 降级指标
功能变化：
1. POST /v1/chat 改为 async 路由。
2. 支持注入任务队列，需要 LLM 的请求可返回 queued。
3. 未注入队列时保持 v0.1.0 同步 Agent 行为。
4. v0.2.2: 接入认证 dependency (require_auth)，tenant 由认证上下文校验。
5. v0.2.3: Redis 降级和队列拒绝时记录运行期指标。
6. v0.2.3: Chat 请求写入脱敏审计日志，不记录用户消息、context 或 token。
"""

from __future__ import annotations

import logging
from typing import Protocol

from fastapi import APIRouter, Depends, FastAPI, HTTPException

from src.customer_service.concurrency.degradation import (
    DegradationAction,
    DegradationPolicy,
)
from src.customer_service.concurrency.queue import QueueStatus
from src.customer_service.concurrency.redis_client import RedisHealth
from src.customer_service.concurrency.runtime_metrics import RuntimeMetrics
from src.customer_service.schemas.chat import AnswerMode, ChatAnswer, ChatRequest, ChatResponse
from src.customer_service.security.context import SecurityContext, require_auth
from src.customer_service.security.idempotency import make_idempotency_key
from src.customer_service.service.customer_agent import CustomerAgent

CHAT_AUDIT_LOGGER = logging.getLogger("customer_service.chat.audit")


class TaskQueue(Protocol):
    """Chat API 需要的最小任务队列接口。"""

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict,
        idempotency_key: str,
    ):
        """把需要慢处理的聊天请求放入队列。"""


def create_chat_router(
    agent: CustomerAgent | None = None,
    task_queue: TaskQueue | None = None,
    degradation_policy: DegradationPolicy | None = None,
    redis_health: RedisHealth | None = None,
    metrics: RuntimeMetrics | None = None,
):
    """创建包含 /v1/chat 的 FastAPI 应用，便于单独测试。"""
    app = FastAPI(title="CustomerService Chat API")
    app.include_router(
        build_chat_router(
            agent or CustomerAgent(),
            task_queue=task_queue,
            degradation_policy=degradation_policy,
            redis_health=redis_health,
            metrics=metrics,
        )
    )
    return app


def build_chat_router(
    agent: CustomerAgent,
    task_queue: TaskQueue | None = None,
    degradation_policy: DegradationPolicy | None = None,
    redis_health: RedisHealth | None = None,
    metrics: RuntimeMetrics | None = None,
) -> APIRouter:
    """构建 Chat API router，接入认证 dependency 和 tenant 校验。

    学习说明：
    metrics 是可选依赖。单元测试可以传 InMemoryRuntimeMetrics，
    生产应用可以传 RedisRuntimeMetrics。这样 Chat API 不需要知道
    指标到底存在内存里还是 Redis 里。

    指标设计：
    - degraded_total 表示系统进入降级路径；
    - rejected_total 表示队列满或背压导致慢任务被拒绝；
    - 队列拒绝通常也是一种降级，所以两个指标可能同时增加。
    """
    router = APIRouter(
        prefix="/v1",
        tags=["chat"],
        dependencies=[Depends(require_auth)],  # v0.2.2: 公开 API 默认需要认证
    )

    @router.post("/chat", response_model=ChatResponse)
    async def chat(
        request: ChatRequest,
        ctx: SecurityContext = Depends(require_auth),  # noqa: B008
    ) -> ChatResponse:
        """处理客服聊天请求。

        认证后校验请求 tenant 与认证 tenant 一致（M3 实现）。
        """
        # v0.2.2 M3: tenant 绑定校验
        # 若认证上下文中包含 tenant_id，校验与请求体的 tenant 一致
        if ctx.tenant_id and ctx.tenant_id != request.tenant_id:
            raise HTTPException(
                status_code=403,
                detail="tenant mismatch",
            )

        if task_queue is not None or degradation_policy is not None:
            rule_result = agent.route_rules(message=request.message, context=request.context)
            if not rule_result.llm_used:
                _audit_chat(
                    tenant_id=request.tenant_id,
                    result="success",
                    answer_mode=AnswerMode.RULE.value,
                    intent=rule_result.intent.value,
                )
                return ChatResponse(
                    success=True,
                    data=ChatAnswer(
                        answer=rule_result.answer,
                        answer_mode=AnswerMode.RULE,
                        llm_used=False,
                        intent=rule_result.intent.value,
                    ),
                )

            if task_queue is None and degradation_policy is not None and redis_health is not None:
                degradation = degradation_policy.decide(
                    redis_health=redis_health,
                    llm_required=True,
                )
                if degradation.action == DegradationAction.REJECT_SLOW_TASK:
                    _increment_metric(metrics, "degraded_total")
                    _audit_chat(
                        tenant_id=request.tenant_id,
                        result="degraded",
                        answer_mode=AnswerMode.FALLBACK.value,
                        intent=rule_result.intent.value,
                    )
                    return ChatResponse(
                        success=True,
                        data=ChatAnswer(
                            answer=degradation.fallback_answer or "系统繁忙，请稍后重试。",
                            answer_mode=AnswerMode.FALLBACK,
                            llm_used=False,
                            intent=rule_result.intent.value,
                            retry_after_seconds=degradation.retry_after_seconds,
                        ),
                    )

            decision = task_queue.enqueue(
                tenant_id=request.tenant_id,
                message=request.message,
                context={**request.context, "locale": request.locale},
                idempotency_key=make_idempotency_key(
                    tenant_id=request.tenant_id,
                    message=request.message,
                    locale=request.locale,
                ),
            )
            if decision.status == QueueStatus.REJECTED:
                _increment_metric(metrics, "rejected_total")
                _increment_metric(metrics, "degraded_total")
                _audit_chat(
                    tenant_id=request.tenant_id,
                    result="rejected",
                    answer_mode=AnswerMode.FALLBACK.value,
                    intent=rule_result.intent.value,
                )
                return ChatResponse(
                    success=True,
                    data=ChatAnswer(
                        answer="当前咨询人数较多，请稍后再试或联系人工客服。",
                        answer_mode=AnswerMode.FALLBACK,
                        llm_used=False,
                        intent=rule_result.intent.value,
                        retry_after_seconds=decision.retry_after_seconds,
                    ),
                )
            _audit_chat(
                tenant_id=request.tenant_id,
                result="queued",
                answer_mode=AnswerMode.QUEUED.value,
                intent=rule_result.intent.value,
            )
            return ChatResponse(
                success=True,
                data=ChatAnswer(
                    answer_mode=AnswerMode.QUEUED,
                    llm_used=False,
                    intent=rule_result.intent.value,
                    task_id=decision.task_id,
                    queue_position=decision.queue_position,
                    retry_after_seconds=decision.retry_after_seconds,
                ),
            )

        answer = agent.chat(
            tenant_id=request.tenant_id,
            message=request.message,
            context=request.context,
            locale=request.locale,
        )
        _audit_chat(
            tenant_id=request.tenant_id,
            result="success",
            answer_mode=answer.answer_mode.value,
            intent=answer.intent,
        )
        return ChatResponse(success=True, data=answer)

    return router


def _increment_metric(metrics: RuntimeMetrics | None, name: str) -> None:
    """递增运行期指标；未配置 metrics 时保持原行为。

    学习说明：
    旧调用路径可能没有传 metrics。用这个小函数集中处理 None，
    可以避免在每个业务分支里重复写 if metrics is not None。
    """
    if metrics is not None:
        metrics.increment(name)


def _audit_chat(*, tenant_id: str, result: str, answer_mode: str, intent: str) -> None:
    """写入 Chat API 脱敏审计日志，不记录 message、context、token。

    学习说明：
    客服对话可能包含手机号、邮箱、订单号等敏感信息。
    审计日志只需要记录“发生了什么”和“走了哪条路径”，
    不应该记录用户原始消息或完整上下文。
    """
    CHAT_AUDIT_LOGGER.info(
        "action=chat.request result=%s tenant_id=%s answer_mode=%s intent=%s",
        result,
        tenant_id,
        answer_mode,
        intent,
    )
