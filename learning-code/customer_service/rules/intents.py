"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 8 - 低 token 规则引擎
功能变化：
1. 新增 RuleIntent 学习镜像。
2. 新增 RuleResult 学习镜像。
3. 解释规则命中结果如何告知后续 Chat API 是否需要调用 LLM。
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel


class RuleIntent(StrEnum):
    """
    低 token 规则引擎支持的意图。

    学习说明：
    LLM_REQUIRED 是一个特殊意图，表示规则无法确定回答，需要进入后续知识库或 LLM 流程。
    """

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
    """
    规则路由结果。

    字段说明：
        intent: 命中的规则意图。
        answer: 规则直接生成的答案。需要 LLM 时为空字符串。
        llm_used: 当前阶段是否已经调用 LLM。规则回复固定为 False。
    """

    intent: RuleIntent
    answer: str
    llm_used: bool = False