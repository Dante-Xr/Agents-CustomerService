"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 8 - 低 token 规则引擎
功能变化：
1. 新增 RuleIntent 意图枚举。
2. 新增 RuleResult 规则路由结果模型。
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel


class RuleIntent(StrEnum):
    """低 token 规则引擎支持的意图。"""

    GREETING = "greeting"
    THANKS = "thanks"
    GOODBYE = "goodbye"
    MISSING_ORDER_ID = "missing_order_id"
    LOGIN_REQUIRED = "login_required"
    ORDER_STATUS = "order_status"
    SHIPPING_STATUS = "shipping_status"
    PRODUCT_INFO = "product_info"
    LLM_REQUIRED = "llm_required"


class RuleResult(BaseModel):
    """规则路由结果。"""

    intent: RuleIntent
    answer: str
    llm_used: bool = False