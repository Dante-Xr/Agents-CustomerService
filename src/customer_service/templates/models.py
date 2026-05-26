"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 7 - 回复模板系统
功能变化：
1. 新增 TemplateType 和 TemplateStatus 枚举。
2. 新增 ReplyTemplate 模板模型。
3. 新增 RenderedTemplate 模板渲染结果模型。
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field


class TemplateType(StrEnum):
    """回复模板类型。"""

    EXACT_REPLY = "exact_reply"
    FOLLOWUP = "followup"


class TemplateStatus(StrEnum):
    """模板生命周期状态。"""

    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ReplyTemplate(BaseModel):
    """客服回复模板。"""

    id: str = Field(default_factory=lambda: str(uuid4()))
    tenant_id: str
    locale: str
    intent: str
    template_type: TemplateType
    content: str
    required_fields: set[str] = Field(default_factory=set)
    fallback_content: str
    status: TemplateStatus = TemplateStatus.DRAFT
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    published_at: datetime | None = None
    archived_at: datetime | None = None

    def publish(self) -> "ReplyTemplate":
        """返回发布后的模板。"""
        now = datetime.now(UTC)
        return self.model_copy(
            update={
                "status": TemplateStatus.PUBLISHED,
                "published_at": now,
                "archived_at": None,
                "updated_at": now,
            }
        )

    def archive(self) -> "ReplyTemplate":
        """返回归档后的模板。"""
        now = datetime.now(UTC)
        return self.model_copy(
            update={
                "status": TemplateStatus.ARCHIVED,
                "archived_at": now,
                "updated_at": now,
            }
        )


class RenderedTemplate(BaseModel):
    """模板渲染结果。"""

    answer: str
    template_id: str | None = None
    missing_fields: set[str] = Field(default_factory=set)
    llm_used: bool = False