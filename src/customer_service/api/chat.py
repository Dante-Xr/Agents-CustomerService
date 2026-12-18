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
from collections.abc import Callable
from typing import Protocol
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from starlette.concurrency import run_in_threadpool

from src.customer_service.api.availability import require_storage
from src.customer_service.concurrency.coordinated_queue import CoordinatedQueue
from src.customer_service.concurrency.degradation import (
    DegradationAction,
    DegradationPolicy,
)
from src.customer_service.concurrency.queue import QueueStatus
from src.customer_service.concurrency.redis_client import RedisHealth, RedisHealthStatus
from src.customer_service.concurrency.runtime_metrics import RuntimeMetrics
from src.customer_service.concurrency.tasks import task_payload_fingerprint
from src.customer_service.schemas.chat import AnswerMode, ChatAnswer, ChatRequest, ChatResponse
from src.customer_service.security.context import SecurityContext, require_auth
from src.customer_service.security.credentials import contains_credentials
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
        locale: str | None = None,
    ):
        """把需要慢处理的聊天请求放入队列。"""

    def reserve_direct(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict,
        idempotency_key: str,
        locale: str,
        direct_reply: dict,
    ):
        """登记规则直答并复用同消息已有结果。"""


def create_chat_router(
    agent: CustomerAgent | None = None,
    task_queue: TaskQueue | None = None,
    degradation_policy: DegradationPolicy | None = None,
    redis_health: RedisHealth | None = None,
    redis_health_check: Callable[[], RedisHealth] | None = None,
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
            redis_health_check=redis_health_check,
            metrics=metrics,
        )
    )
    return app


def build_chat_router(
    agent: CustomerAgent,
    task_queue: TaskQueue | None = None,
    degradation_policy: DegradationPolicy | None = None,
    redis_health: RedisHealth | None = None,
    redis_health_check: Callable[[], RedisHealth] | None = None,
    metrics: RuntimeMetrics | None = None,
    sync_idempotency=None,
) -> APIRouter:
    """构建 Chat API router，接入认证 dependency 和 tenant 校验。"""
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

        # 凭据只允许通过受保护的认证通道传递，不能进入模型或队列载荷。
        if contains_credentials(request.message) or contains_credentials(request.context):
            raise HTTPException(status_code=400, detail="credential data is not allowed in chat")

        if (
            task_queue is None and degradation_policy is not None and sync_idempotency is not None
            and all((request.customer_id, request.conversation_id, request.message_id))
        ):
            # 缺少 Redis 客户端无法核对已有队列意图，不可通过规则直答绕过持久去重。
            raise HTTPException(status_code=503, detail="task service unavailable")

        if task_queue is not None or degradation_policy is not None:
            rule_result = agent.route_rules(message=request.message, context=request.context)
            identity = (request.customer_id, request.conversation_id, request.message_id)
            request_queue = (
                CoordinatedQueue(task_queue, sync_idempotency)
                if task_queue is not None and sync_idempotency is not None and all(identity)
                else task_queue
            )
            identity_fields = (
                {
                    "customer_id": identity[0],
                    "conversation_id": identity[1],
                    "message_id": identity[2],
                }
                if all(identity)
                else {"request_nonce": uuid4().hex}
            )
            idempotency_key = make_idempotency_key(
                tenant_id=request.tenant_id,
                message="" if all(identity) else request.message,
                locale="" if all(identity) else request.locale,
                extra_fields=identity_fields,
            )
            decision = None
            # Redis 客户端可在启动失败后恢复；每次请求检查当前状态，避免误报可用。
            current_health = (
                redis_health_check() if redis_health_check is not None else redis_health
            )
            needs_storage = rule_result.llm_used or all(identity)
            if (
                task_queue is not None
                and needs_storage
                and current_health is not None
                and current_health.status != RedisHealthStatus.AVAILABLE
            ):
                raise HTTPException(status_code=503, detail="task service unavailable")
            if not rule_result.llm_used:
                direct_answer = ChatAnswer(
                    answer=rule_result.answer,
                    answer_mode=AnswerMode.RULE,
                    llm_used=False,
                    intent=rule_result.intent.value,
                )
                if task_queue is not None and all(identity):
                    decision = require_storage(
                        request_queue.reserve_direct,
                        tenant_id=request.tenant_id,
                        message=request.message,
                        context=request.context,
                        locale=request.locale,
                        idempotency_key=idempotency_key,
                        direct_reply=direct_answer.model_dump(mode="json"),
                    )
                    if decision.status == QueueStatus.CONFLICT:
                        raise HTTPException(
                            status_code=409, detail="message identity payload conflict"
                        )
                    if decision.status == QueueStatus.REJECTED:
                        raise HTTPException(
                            status_code=503, detail="idempotency record unavailable"
                        )
                    if decision.direct_reply is not None:
                        direct_answer = ChatAnswer.model_validate(decision.direct_reply)
                    else:
                        # 同一消息已先进入队列，继续返回原任务以免重复交付。
                        direct_answer = None
                if direct_answer is not None:
                    _audit_chat(
                        tenant_id=request.tenant_id,
                        result="success",
                        answer_mode=direct_answer.answer_mode.value,
                        intent=direct_answer.intent or "unknown",
                    )
                    return ChatResponse(success=True, data=direct_answer)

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

            if decision is None:
                decision = require_storage(
                    request_queue.enqueue,
                    tenant_id=request.tenant_id,
                    message=request.message,
                    context=request.context,
                    locale=request.locale,
                    idempotency_key=idempotency_key,
                )
            if decision.status == QueueStatus.CONFLICT:
                raise HTTPException(status_code=409, detail="message identity payload conflict")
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
            if decision.direct_reply is not None:
                return ChatResponse(
                    success=True, data=ChatAnswer.model_validate(decision.direct_reply)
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

        identity = (request.customer_id, request.conversation_id, request.message_id)
        if sync_idempotency is not None and all(identity):
            key = make_idempotency_key(
                tenant_id=request.tenant_id, message="", locale="",
                extra_fields={"customer_id": identity[0], "conversation_id": identity[1],
                              "message_id": identity[2]},
            )
            # 同步模型和数据库操作不能阻塞事件循环；重复请求在数据库锁内等待。
            answer, conflict = await run_in_threadpool(
                require_storage, sync_idempotency.execute,
                key=key,
                payload_hash=task_payload_fingerprint(
                    request.message, request.context, request.locale
                ),
                generate=lambda: agent.chat(
                    tenant_id=request.tenant_id, message=request.message,
                    context=request.context, locale=request.locale,
                ),
            )
            if conflict:
                raise HTTPException(status_code=409, detail="message identity payload conflict")
        else:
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
    """尽力记录指标，避免指标故障改变客服请求的最终结果。"""
    if metrics is not None:
        try:
            metrics.increment(name)
        except Exception as exc:
            CHAT_AUDIT_LOGGER.warning("Metric update failed: %s", type(exc).__name__)


def _audit_chat(*, tenant_id: str, result: str, answer_mode: str, intent: str) -> None:
    """写入 Chat API 脱敏审计日志，不记录 message、context、token。"""
    CHAT_AUDIT_LOGGER.info(
        "action=chat.request result=%s tenant_id=%s answer_mode=%s intent=%s",
        result,
        tenant_id,
        answer_mode,
        intent,
    )
