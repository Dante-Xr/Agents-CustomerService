"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增 KnowledgeStatus 状态枚举。
2. 新增 KnowledgeEntry 知识条目模型。
3. 新增知识条目创建、更新和状态变更辅助方法。
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field


class KnowledgeStatus(StrEnum):
    """知识条目生命周期状态。"""

    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class KnowledgeEntry(BaseModel):
    """服务自身维护的知识库条目。"""

    id: str = Field(default_factory=lambda: str(uuid4()))
    tenant_id: str
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    status: KnowledgeStatus = KnowledgeStatus.DRAFT
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    published_at: datetime | None = None
    archived_at: datetime | None = None

    def update(self, title: str, content: str, tags: list[str]) -> "KnowledgeEntry":
        """返回更新标题、正文和标签后的新条目。"""
        return self.model_copy(
            update={
                "title": title,
                "content": content,
                "tags": tags,
                "updated_at": datetime.now(UTC),
            }
        )

    def publish(self) -> "KnowledgeEntry":
        """返回发布后的新条目。"""
        now = datetime.now(UTC)
        return self.model_copy(
            update={
                "status": KnowledgeStatus.PUBLISHED,
                "published_at": now,
                "archived_at": None,
                "updated_at": now,
            }
        )

    def archive(self) -> "KnowledgeEntry":
        """返回归档后的新条目。"""
        now = datetime.now(UTC)
        return self.model_copy(
            update={
                "status": KnowledgeStatus.ARCHIVED,
                "archived_at": now,
                "updated_at": now,
            }
        )