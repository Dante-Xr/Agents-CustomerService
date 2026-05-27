"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 8 - 低 token 规则引擎
功能变化：
1. 新增 RuleRouter 学习镜像。
2. 解释规则匹配顺序和为什么确定性问题要先于 LLM 处理。

学习说明：
RuleRouter 是低 token 回复的入口。
它先识别问候、感谢、结束语，再识别订单、物流、商品等结构化上下文场景。
只有规则无法确定时，才返回 LLM_REQUIRED。
"""

from __future__ import annotations

from collections.abc import Mapping

from src.customer_service.rules.intents import RuleIntent, RuleResult
from src.customer_service.rules.replies import (
    goodbye_reply,
    greeting_reply,
    login_required_reply,
    missing_order_id_reply,
    order_status_reply,
    product_info_reply,
    shipping_status_reply,
    thanks_reply,
)


class RuleRouter:
    """
    低 token 规则路由器。

    学习说明：
    路由器返回 RuleResult，而不是直接返回字符串。
    这样 Chat API 可以知道 answer_mode、intent、llm_used 等结构化信息。
    """

    def route(self, *, message: str, context: Mapping[str, object]) -> RuleResult:
        """
        根据用户消息和上下文字段返回规则结果。

        参数：
            message: 用户输入。
            context: 宿主站或前序模块提供的安全上下文字段。

        返回：
            RuleResult：包含意图、答案和是否使用 LLM。

        调试建议：
            如果规则没有命中，先检查 message 是否包含关键词，再检查 context 字段是否齐全。
        """
        normalized = message.strip().lower()

        if _contains_any(normalized, {"你好", "您好", "hi", "hello"}):
            return RuleResult(intent=RuleIntent.GREETING, answer=greeting_reply(), llm_used=False)

        if _contains_any(normalized, {"谢谢", "感谢", "thanks", "thank you"}):
            return RuleResult(intent=RuleIntent.THANKS, answer=thanks_reply(), llm_used=False)

        if _contains_any(normalized, {"再见", "拜拜", "bye", "结束"}):
            return RuleResult(intent=RuleIntent.GOODBYE, answer=goodbye_reply(), llm_used=False)

        if _is_order_query(normalized):
            if context.get("is_logged_in") is False:
                return RuleResult(intent=RuleIntent.LOGIN_REQUIRED, answer=login_required_reply(), llm_used=False)
            if not context.get("order_id"):
                return RuleResult(intent=RuleIntent.MISSING_ORDER_ID, answer=missing_order_id_reply(), llm_used=False)
            if context.get("order_status"):
                return RuleResult(intent=RuleIntent.ORDER_STATUS, answer=order_status_reply(context), llm_used=False)

        if _is_shipping_query(normalized) and _has_fields(context, {"order_id", "shipping_status", "tracking_number"}):
            return RuleResult(intent=RuleIntent.SHIPPING_STATUS, answer=shipping_status_reply(context), llm_used=False)

        if _is_product_query(normalized) and _has_fields(context, {"product_name", "product_price", "stock_status"}):
            return RuleResult(intent=RuleIntent.PRODUCT_INFO, answer=product_info_reply(context), llm_used=False)

        return RuleResult(intent=RuleIntent.LLM_REQUIRED, answer="", llm_used=True)


def _contains_any(message: str, keywords: set[str]) -> bool:
    """判断消息是否包含任意关键词。"""
    return any(keyword in message for keyword in keywords)


def _is_order_query(message: str) -> bool:
    """判断是否为订单相关问题。"""
    return _contains_any(message, {"订单", "order"})


def _is_shipping_query(message: str) -> bool:
    """判断是否为物流相关问题。"""
    return _contains_any(message, {"物流", "快递", "配送", "到哪", "tracking", "shipping"})


def _is_product_query(message: str) -> bool:
    """判断是否为商品相关问题。"""
    return _contains_any(message, {"商品", "价格", "多少钱", "库存", "product", "price", "stock"})


def _has_fields(context: Mapping[str, object], fields: set[str]) -> bool:
    """判断上下文是否包含所有必要字段且字段值非空。"""
    return all(bool(context.get(field)) for field in fields)