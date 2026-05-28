"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 9 - Chat API
功能变化：
1. 新增 CustomerAgent 主编排服务。
2. 串联低 token 规则引擎和 LLM fallback。
3. 上下文不足时优先规则追问，避免编造订单或退款结果。
4. LLM 超时时返回安全 fallback。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.customer_service.llm.base import FakeChatModel
from src.customer_service.rules.intents import RuleIntent
from src.customer_service.rules.router import RuleRouter
from src.customer_service.schemas.chat import AnswerMode, ChatAnswer


class CustomerAgent:
    """电商智能客服主编排服务。"""

    def __init__(self, *, llm=None, rule_router: RuleRouter | None = None) -> None:
        self.llm = llm or FakeChatModel(model="fake-chat-model")
        self.rule_router = rule_router or RuleRouter()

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
        rule_result = self.rule_router.route(message=message, context=safe_context)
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