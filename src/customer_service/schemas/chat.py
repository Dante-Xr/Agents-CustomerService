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

from pydantic import BaseModel, Field, model_validator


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

    tenant_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    message: str = Field(min_length=1, max_length=8000)
    context: dict[str, Any] = Field(default_factory=dict)
    locale: str = Field(default="zh-CN", min_length=2, max_length=32)
    # 这些标识仅供可信宿主服务设置，不替代顾客身份或订单授权。
    customer_id: str | None = Field(default=None, min_length=1, max_length=128)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=128)
    message_id: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def validate_message_identity(self) -> ChatRequest:
        """身份字段必须成组提供，避免部分标识被误认为可以安全去重。"""
        fields = (self.customer_id, self.conversation_id, self.message_id)
        if any(value is not None for value in fields) and not all(fields):
            raise ValueError(
                "customer_id, conversation_id and message_id must be provided together"
            )
        if any(value is not None and not value.strip() for value in fields):
            raise ValueError("message identity fields must not be blank")
        return self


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
