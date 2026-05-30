"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 19 - 将 Chat API 改造为 async 入口
功能变化：
1. 新增 route_rules 方法，供 API 层在入队前执行低成本规则预判。
2. 保留 chat 同步编排行为，未注入队列时兼容 v0.1.0。
3. LLM 超时时仍返回安全 fallback。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.customer_service.llm.base import FakeChatModel
from src.customer_service.rules.intents import RuleIntent, RuleResult
from src.customer_service.rules.router import RuleRouter
from src.customer_service.schemas.chat import AnswerMode, ChatAnswer


class CustomerAgent:
    """电商智能客服主编排服务。"""

    def __init__(self, *, llm=None, rule_router: RuleRouter | None = None) -> None:
        self.llm = llm or FakeChatModel(model="fake-chat-model")
        self.rule_router = rule_router or RuleRouter()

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
    ) -> ChatAnswer:
        """处理单轮客服对话。"""
        safe_context = dict(context or {})
        rule_result = self.route_rules(message=message, context=safe_context)
        if rule_result.intent != RuleIntent.LLM_REQUIRED:
            return ChatAnswer(
                answer=rule_result.answer,
                answer_mode=AnswerMode.RULE,
                llm_used=False,
                intent=rule_result.intent.value,
            )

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
            return ChatAnswer(
                answer="暂时无法生成完整回复，请稍后再试或联系人工客服。",
                answer_mode=AnswerMode.FALLBACK,
                llm_used=True,
                intent=RuleIntent.LLM_REQUIRED.value,
            )

        return ChatAnswer(
            answer=str(llm_answer),
            answer_mode=AnswerMode.LLM,
            llm_used=True,
            intent=RuleIntent.LLM_REQUIRED.value,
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
