"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 9 - Chat API
功能变化：
1. 新增 ChatRequest、ChatAnswer、ChatResponse 学习镜像。
2. 新增 AnswerMode 学习镜像。
3. 解释 Chat API 标准响应结构。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class AnswerMode(StrEnum):
    """
    聊天回答来源。

    学习说明：
    answer_mode 能告诉前端这次回答来自规则、模板、知识库、LLM 还是 fallback。
    这对调试 token 消耗和客服质量很重要。
    """

    RULE = "rule"
    TEMPLATE = "template"
    KNOWLEDGE = "knowledge"
    LLM = "llm"
    FALLBACK = "fallback"


class ChatRequest(BaseModel):
    """
    聊天请求体。

    字段说明：
        tenant_id: 独立站或店铺标识。
        message: 用户输入。
        context: 宿主站传入的安全上下文字段。
        locale: 语言区域。
    """

    tenant_id: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)
    locale: str = "zh-CN"


class ChatAnswer(BaseModel):
    """聊天回答数据。"""

    answer: str
    answer_mode: AnswerMode
    llm_used: bool
    intent: str | None = None
    knowledge_sources: list[str] = Field(default_factory=list)
    missing_fields: set[str] = Field(default_factory=set)


class ChatResponse(BaseModel):
    """Chat API 标准响应。"""

    success: bool = True
    data: ChatAnswer