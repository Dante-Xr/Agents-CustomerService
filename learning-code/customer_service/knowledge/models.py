"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增 KnowledgeStatus 学习镜像。
2. 新增 KnowledgeEntry 学习镜像。
3. 解释知识条目的状态流转和时间字段。

学习说明：
models.py 用来定义数据结构，不直接处理业务流程。
KnowledgeEntry 表示一条知识内容，状态从 draft 到 published，再到 archived。
只有 published 状态会进入聊天检索。
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field


class KnowledgeStatus(StrEnum):
    """
    知识条目生命周期状态。

    学习说明：
    StrEnum 是字符串枚举，既有枚举的清晰含义，又能像字符串一样序列化到 JSON。
    """

    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class KnowledgeEntry(BaseModel):
    """
    服务自身维护的知识库条目。

    字段说明：
        id: 条目唯一 id，默认使用 uuid4 生成。
        tenant_id: 租户 id，用于隔离不同独立站或店铺的数据。
        title: 知识标题。
        content: 知识正文。
        tags: 标签，用于检索和分类。
        status: 生命周期状态。
        created_at / updated_at: 创建和更新时间。
        published_at / archived_at: 发布和归档时间。
    """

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
        """
        返回更新标题、正文和标签后的新条目。

        学习说明：
        这里使用 model_copy(update=...)，避免直接修改原对象。
        这种写法更接近不可变数据的思路，便于测试和追踪状态变化。
        """
        return self.model_copy(
            update={
                "title": title,
                "content": content,
                "tags": tags,
                "updated_at": datetime.now(UTC),
            }
        )

    def publish(self) -> "KnowledgeEntry":
        """返回发布后的新条目，使其可以被聊天检索。"""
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
        """返回归档后的新条目，使其退出聊天检索。"""
        now = datetime.now(UTC)
        return self.model_copy(
            update={
                "status": KnowledgeStatus.ARCHIVED,
                "archived_at": now,
                "updated_at": now,
            }
        )