"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 9 - Chat API
功能变化：
1. 新增 ChatRequest、ChatAnswer、ChatResponse 模型。
2. 新增 AnswerMode 枚举，标识 rule、template、knowledge、llm、fallback。
3. 统一 Chat API 响应结构。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class AnswerMode(StrEnum):
    """聊天回答来源。"""

    RULE = "rule"
    TEMPLATE = "template"
    KNOWLEDGE = "knowledge"
    LLM = "llm"
    FALLBACK = "fallback"


class ChatRequest(BaseModel):
    """聊天请求体。"""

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