"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 7 - 回复模板系统
功能变化：
1. 新增 TemplateType 和 TemplateStatus 学习镜像。
2. 新增 ReplyTemplate 和 RenderedTemplate 学习镜像。
3. 解释模板状态、字段要求和渲染结果。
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
    """
    客服回复模板。

    字段说明：
        tenant_id: 租户 id，确保不同独立站模板隔离。
        locale: 语言区域，例如 zh-CN、en-US。
        intent: 意图，例如 order_status、thanks。
        template_type: 模板类型。
        content: 可渲染内容，支持 {{ field }} 变量。
        required_fields: 渲染前必须存在的字段集合。
        fallback_content: 必需字段缺失时返回的追问或兜底回复。
    """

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
        """返回发布后的模板。只有发布模板才能被客服对话使用。"""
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
        """返回归档后的模板。归档模板不会继续匹配对话。"""
        now = datetime.now(UTC)
        return self.model_copy(
            update={
                "status": TemplateStatus.ARCHIVED,
                "archived_at": now,
                "updated_at": now,
            }
        )


class RenderedTemplate(BaseModel):
    """
    模板渲染结果。

    学习说明：
    llm_used 固定为 False，表示这类回复没有消耗大模型 token。
    missing_fields 用于告诉上层为什么返回了追问模板。
    """

    answer: str
    template_id: str | None = None
    missing_fields: set[str] = Field(default_factory=set)
    llm_used: bool = False