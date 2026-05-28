"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 8 - 低 token 规则引擎
功能变化：
1. 新增 RuleRouter 规则路由器。
2. 问候、感谢、结束语直接规则回复。
3. 查订单缺订单号、未登录查订单直接规则回复。
4. 商品、订单、物流字段齐全时直接规则回复。
5. 模糊问题返回 LLM_REQUIRED，交给后续 LLM 流程。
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
    """低 token 规则路由器。"""

    def route(self, *, message: str, context: Mapping[str, object]) -> RuleResult:
        """根据用户消息和上下文字段返回规则结果。"""
        normalized = message.strip().lower()

        if _contains_any(normalized, {"你好", "您好", "hi", "hello"}):
            return RuleResult(intent=RuleIntent.GREETING, answer=greeting_reply(), llm_used=False)

        if _contains_any(normalized, {"谢谢", "感谢", "thanks", "thank you"}):
            return RuleResult(intent=RuleIntent.THANKS, answer=thanks_reply(), llm_used=False)

        if _contains_any(normalized, {"再见", "拜拜", "bye", "结束"}):
            return RuleResult(intent=RuleIntent.GOODBYE, answer=goodbye_reply(), llm_used=False)

        if _is_order_query(normalized):
            if context.get("is_logged_in") is False:
                return RuleResult(
                    intent=RuleIntent.LOGIN_REQUIRED,
                    answer=login_required_reply(),
                    llm_used=False,
                )
            if not context.get("order_id"):
                return RuleResult(
                    intent=RuleIntent.MISSING_ORDER_ID,
                    answer=missing_order_id_reply(),
                    llm_used=False,
                )
            if context.get("order_status"):
                return RuleResult(
                    intent=RuleIntent.ORDER_STATUS,
                    answer=order_status_reply(context),
                    llm_used=False,
                )

        if _is_shipping_query(normalized) and _has_fields(
            context,
            {"order_id", "shipping_status", "tracking_number"},
        ):
            return RuleResult(
                intent=RuleIntent.SHIPPING_STATUS,
                answer=shipping_status_reply(context),
                llm_used=False,
            )

        if _is_product_query(normalized) and _has_fields(
            context,
            {"product_name", "product_price", "stock_status"},
        ):
            return RuleResult(
                intent=RuleIntent.PRODUCT_INFO,
                answer=product_info_reply(context),
                llm_used=False,
            )

        return RuleResult(intent=RuleIntent.LLM_REQUIRED, answer="", llm_used=True)


def _contains_any(message: str, keywords: set[str]) -> bool:
    return any(keyword in message for keyword in keywords)


def _is_order_query(message: str) -> bool:
    return _contains_any(message, {"订单", "order"})


def _is_shipping_query(message: str) -> bool:
    return _contains_any(message, {"物流", "快递", "配送", "到哪", "tracking", "shipping"})


def _is_product_query(message: str) -> bool:
    return _contains_any(message, {"商品", "价格", "多少钱", "库存", "product", "price", "stock"})


def _has_fields(context: Mapping[str, object], fields: set[str]) -> bool:
    return all(bool(context.get(field)) for field in fields)