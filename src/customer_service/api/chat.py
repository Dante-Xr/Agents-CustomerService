"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 19 - 将 Chat API 改造为 async 入口
功能变化：
1. POST /v1/chat 改为 async 路由。
2. 支持注入任务队列，需要 LLM 的请求可返回 queued。
3. 未注入队列时保持 v0.1.0 同步 Agent 行为。
"""

from __future__ import annotations

from typing import Protocol

from fastapi import APIRouter, FastAPI

from src.customer_service.concurrency.degradation import (
    DegradationAction,
    DegradationPolicy,
)
from src.customer_service.concurrency.queue import QueueStatus
from src.customer_service.concurrency.redis_client import RedisHealth
from src.customer_service.schemas.chat import AnswerMode, ChatAnswer, ChatRequest, ChatResponse
from src.customer_service.service.customer_agent import CustomerAgent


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
):
    """创建包含 /v1/chat 的 FastAPI 应用，便于单独测试。"""
    app = FastAPI(title="CustomerService Chat API")
    app.include_router(
        build_chat_router(
            agent or CustomerAgent(),
            task_queue=task_queue,
            degradation_policy=degradation_policy,
            redis_health=redis_health,
        )
    )
    return app


def build_chat_router(
    agent: CustomerAgent,
    task_queue: TaskQueue | None = None,
    degradation_policy: DegradationPolicy | None = None,
    redis_health: RedisHealth | None = None,
) -> APIRouter:
    """构建 Chat API router。"""
    router = APIRouter(prefix="/v1", tags=["chat"])

    @router.post("/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        """处理客服聊天请求。"""
        if task_queue is not None or degradation_policy is not None:
            rule_result = agent.route_rules(message=request.message, context=request.context)
            if not rule_result.llm_used:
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
                    return ChatResponse(
                        success=True,
                        data=ChatAnswer(
                            answer=degradation.fallback_answer or "?????????????",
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
                idempotency_key=f"{request.tenant_id}:{request.message}:{request.locale}",
            )
            if decision.status == QueueStatus.REJECTED:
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
        return ChatResponse(success=True, data=answer)

    return router
