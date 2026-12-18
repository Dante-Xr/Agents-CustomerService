"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 19 - 将 Chat API 改造为 async 入口
功能变化：
1. 新增 route_rules 方法，供 API 层在入队前执行低成本规则预判。
2. 保留 chat 同步编排行为，未注入队列时兼容 v0.1.0。
3. LLM 调用失败时同步请求返回安全 fallback，队列任务保留重试语义。
4. v0.2.4: 支持注入 LLM trace sink，记录脱敏后的 LLM 调用元数据。
5. v0.2.4: 将主链路显式拆为 rule -> template -> knowledge -> llm -> fallback。
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from src.customer_service.llm.base import FakeChatModel
from src.customer_service.rules.intents import RuleIntent, RuleResult
from src.customer_service.rules.router import RuleRouter
from src.customer_service.schemas.chat import AnswerMode, ChatAnswer
from src.customer_service.security.redaction import redact_sensitive_data, redact_sensitive_text
from src.customer_service.service.llm_tracing import LLMTraceSink, build_llm_trace_event


class CustomerAgent:
    """电商智能客服主编排服务。"""

    def __init__(
        self,
        *,
        llm=None,
        rule_router: RuleRouter | None = None,
        llm_trace_sink: LLMTraceSink | None = None,
        template_service=None,
        knowledge_service=None,
    ) -> None:
        self.llm = llm or FakeChatModel(model="fake-chat-model")
        self.rule_router = rule_router or RuleRouter()
        self.llm_trace_sink = llm_trace_sink
        self.template_service = template_service
        self.knowledge_service = knowledge_service
        self.last_pipeline_steps: list[str] = []

    def route_rules(self, *, message: str, context: Mapping[str, Any] | None = None) -> RuleResult:
        """只执行低 token 规则路由，不调用 LLM。"""
        return self.rule_router.route(message=message, context=dict(context or {}))

    def chat(
        self,
        *,
        tenant_id: str,
        message: str,
        context: Mapping[str, Any] | None = None,
        locale: str = "zh-CN",
        propagate_timeout: bool = False,
        propagate_errors: bool = False,
    ) -> ChatAnswer:
        """处理单轮客服对话。"""
        self.last_pipeline_steps = []
        safe_context = dict(context or {})
        self.last_pipeline_steps.append("rule")
        rule_result = self.route_rules(message=message, context=safe_context)
        if rule_result.intent != RuleIntent.LLM_REQUIRED:
            return ChatAnswer(
                answer=rule_result.answer,
                answer_mode=AnswerMode.RULE,
                llm_used=False,
                intent=rule_result.intent.value,
            )

        self.last_pipeline_steps.append("template")
        template_answer = self._try_template_step(
            tenant_id=tenant_id,
            locale=locale,
            intent=rule_result.intent.value,
            context=safe_context,
        )
        if template_answer is not None:
            return template_answer

        self.last_pipeline_steps.append("knowledge")
        knowledge_answer = self._try_knowledge_step(
            tenant_id=tenant_id,
            message=message,
            intent=rule_result.intent.value,
        )
        if knowledge_answer is not None:
            return knowledge_answer

        self.last_pipeline_steps.append("llm")
        started_at = time.perf_counter()
        try:
            llm_answer = self.llm.invoke(
                _build_llm_input(
                    tenant_id=tenant_id,
                    message=message,
                    context=safe_context,
                    locale=locale,
                )
            )
        except Exception as exc:
            # 队列消费者需要区分超时和其他失败，以执行既定重试策略。
            if propagate_errors or (propagate_timeout and isinstance(exc, TimeoutError)):
                raise
            self.last_pipeline_steps.append("fallback")
            self._record_llm_trace(
                tenant_id=tenant_id,
                message=message,
                context=safe_context,
                answer_mode=AnswerMode.FALLBACK.value,
                intent=RuleIntent.LLM_REQUIRED.value,
                latency_ms=(time.perf_counter() - started_at) * 1000,
            )
            return ChatAnswer(
                answer="暂时无法生成完整回复，请稍后再试或联系人工客服。",
                answer_mode=AnswerMode.FALLBACK,
                llm_used=True,
                intent=RuleIntent.LLM_REQUIRED.value,
            )

        self._record_llm_trace(
            tenant_id=tenant_id,
            message=message,
            context=safe_context,
            answer_mode=AnswerMode.LLM.value,
            intent=RuleIntent.LLM_REQUIRED.value,
            latency_ms=(time.perf_counter() - started_at) * 1000,
        )
        return ChatAnswer(
            answer=str(llm_answer),
            answer_mode=AnswerMode.LLM,
            llm_used=True,
            intent=RuleIntent.LLM_REQUIRED.value,
        )

    def _try_template_step(
        self,
        *,
        tenant_id: str,
        locale: str,
        intent: str,
        context: Mapping[str, Any],
    ) -> ChatAnswer | None:
        """尝试模板直答。"""
        if self.template_service is None:
            return None
        rendered = self.template_service.render_exact_reply(
            tenant_id=tenant_id,
            locale=locale,
            intent=intent,
            context=context,
        )
        if not rendered.answer:
            return None
        return ChatAnswer(
            answer=rendered.answer,
            answer_mode=AnswerMode.TEMPLATE,
            llm_used=False,
            intent=intent,
            missing_fields=rendered.missing_fields,
        )

    def _try_knowledge_step(
        self,
        *,
        tenant_id: str,
        message: str,
        intent: str,
    ) -> ChatAnswer | None:
        """尝试知识库直答。"""
        if self.knowledge_service is None:
            return None
        entries = self.knowledge_service.search(tenant_id=tenant_id, query=message, limit=3)
        if not entries:
            return None
        answer = "\n\n".join(entry.content for entry in entries)
        return ChatAnswer(
            answer=answer,
            answer_mode=AnswerMode.KNOWLEDGE,
            llm_used=False,
            intent=intent,
            knowledge_sources=[entry.id for entry in entries],
        )

    def _record_llm_trace(
        self,
        *,
        tenant_id: str,
        message: str,
        context: Mapping[str, Any],
        answer_mode: str,
        intent: str,
        latency_ms: float,
    ) -> None:
        """记录脱敏后的 LLM trace；未配置 sink 时保持零侵入。"""
        if self.llm_trace_sink is None:
            return
        self.llm_trace_sink.record(
            build_llm_trace_event(
                tenant_id=tenant_id,
                llm=self.llm,
                message=message,
                context=context,
                answer_mode=answer_mode,
                intent=intent,
                latency_ms=latency_ms,
            )
        )


def _build_llm_input(
    *,
    tenant_id: str,
    message: str,
    context: Mapping[str, Any],
    locale: str,
) -> dict[str, Any]:
    return {
        "tenant_id": tenant_id,
        "locale": locale,
        # 模型边界执行脱敏；规则与模板仍使用原业务上下文。
        "message": redact_sensitive_text(message),
        "context": redact_sensitive_data(context),
    }
