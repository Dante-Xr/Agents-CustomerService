"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 9 - Chat API
功能变化：
1. 新增 CustomerAgent 学习镜像。
2. 解释主客服 Agent 如何先走规则，再走 LLM。
3. 解释上下文不足时为什么不能编造订单或退款结果。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.customer_service.llm.base import FakeChatModel
from src.customer_service.rules.intents import RuleIntent
from src.customer_service.rules.router import RuleRouter
from src.customer_service.schemas.chat import AnswerMode, ChatAnswer


class CustomerAgent:
    """
    电商智能客服主编排服务。

    学习说明：
    当前阶段先串联规则引擎和 LLM fallback。
    后续会继续接入模板系统、知识库检索和更完整的 LangChain 调用链。
    """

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
        """
        处理单轮客服对话。

        参数：
            tenant_id: 租户 id。
            message: 用户消息。
            context: 宿主站提供的安全上下文。
            locale: 语言区域。

        返回：
            ChatAnswer：标准化回答数据。

        调试建议：
            如果回答不符合预期，先看 answer_mode，再看 intent 和 llm_used。
        """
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
            llm_answer = self.llm.invoke(_build_llm_input(tenant_id=tenant_id, message=message, context=safe_context, locale=locale))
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


def _build_llm_input(*, tenant_id: str, message: str, context: Mapping[str, Any], locale: str) -> dict[str, Any]:
    """构造传给 LLM 的输入对象。"""
    return {
        "tenant_id": tenant_id,
        "locale": locale,
        "message": message,
        "context": dict(context),
    }