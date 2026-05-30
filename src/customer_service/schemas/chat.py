"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 19 - 将 Chat API 改造为 async 入口
功能变化：
1. 新增 queued 回答模式。
2. ChatAnswer 增加 task_id、queue_position、retry_after_seconds 字段。
3. 保持原有 { success, data } 响应结构兼容。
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
    QUEUED = "queued"


class ChatRequest(BaseModel):
    """聊天请求体。"""

    tenant_id: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)
    locale: str = "zh-CN"


class ChatAnswer(BaseModel):
    """聊天回答数据。"""

    answer: str = ""
    answer_mode: AnswerMode
    llm_used: bool
    intent: str | None = None
    knowledge_sources: list[str] = Field(default_factory=list)
    missing_fields: set[str] = Field(default_factory=set)
    task_id: str | None = None
    queue_position: int | None = None
    retry_after_seconds: int | None = None


class ChatResponse(BaseModel):
    """Chat API 标准响应。"""

    success: bool = True
    data: ChatAnswer
