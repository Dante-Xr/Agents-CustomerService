"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 19 - 将 Chat API 改造为 async 入口
功能变化：
1. 新增 route_rules 方法，供 API 层在入队前执行低成本规则预判。
2. 保留 chat 同步编排行为，未注入队列时兼容 v0.1.0。
3. LLM 超时时仍返回安全 fallback。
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
        """
        初始化客服 Agent。

        学习说明：
        - llm：可注入真实 LangChain 模型或测试用 Fake/Echo 模型；
        - rule_router：低 token 规则路由器，用于在调用 LLM 前先尝试直答；
        - llm_trace_sink：可选追踪写入器，未来 Langfuse adapter 会实现这个接口。

        默认不传 llm_trace_sink，表示不记录 LLM trace，保持零侵入。
        """
        self.llm = llm or FakeChatModel(model="fake-chat-model")
        self.rule_router = rule_router or RuleRouter()
        self.llm_trace_sink = llm_trace_sink
        self.template_service = template_service
        self.knowledge_service = knowledge_service
        self.last_pipeline_steps: list[str] = []

    def route_rules(self, *, message: str, context: Mapping[str, Any] | None = None) -> RuleResult:
        """
        只执行低 token 规则路由，不调用 LLM。

        学习说明：
        高频问题先走规则回复，可以减少 token 消耗和 LLM 调用延迟。
        这个方法也被 API 入队逻辑复用：如果命中规则，就不需要把任务放入 Redis 队列。
        """
        return self.rule_router.route(message=message, context=dict(context or {}))

    def chat(
        self,
        *,
        tenant_id: str,
        message: str,
        context: Mapping[str, Any] | None = None,
        locale: str = "zh-CN",
    ) -> ChatAnswer:
        """
        处理单轮客服对话。

        主流程：
        1. 复制 context，避免修改调用方传入的对象；
        2. 先执行规则路由；
        3. 规则未命中后尝试模板直答；
        4. 模板未命中后尝试知识库直答；
        5. 仍未命中才调用 LLM；
        6. LLM 成功或超时时记录脱敏后的 LLM trace。

        last_pipeline_steps 用于学习和测试，展示一次请求经过了哪些 step。
        这些 step 未来可以映射成 LangGraph 的 graph node。
        """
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
        except TimeoutError:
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
        """
        尝试模板直答。

        学习说明：
        模板 step 适合处理可控、确定、合规要求高的回复，例如售后政策、缺字段提示、
        标准欢迎语等。模板命中后不需要调用 LLM。
        """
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
        """
        尝试知识库直答。

        学习说明：
        当前先采用简单直答：知识库命中后把知识内容作为 answer 返回，并记录来源 id。
        后续如果要做 RAG，可以改成“把知识内容补充给 LLM”，但仍然保留 knowledge step。
        """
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
        """
        记录脱敏后的 LLM trace；未配置 sink 时保持零侵入。

        学习说明：
        这个方法是未来接入 Langfuse 的边界。CustomerAgent 不直接依赖 Langfuse SDK，
        只把脱敏事件交给 llm_trace_sink。这样测试、本机调试、真实 Langfuse 写入
        都可以复用同一套接口。
        """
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
        "message": message,
        "context": dict(context),
    }
# 学习说明：v0.2.0 高并发结构
# 这个学习镜像文件用于理解运行版代码，不作为生产部署来源。
# async 表示 API 入口尽快返回；Redis 用于队列、状态、限流和结果共享。
# 队列用于削峰和背压；worker 用于执行 LLM 慢任务；限流用于保护全局和租户级并发。
# 调试建议：先跑对应 pytest，再看任务状态、队列长度、Redis 健康状态和 limiter snapshot。
