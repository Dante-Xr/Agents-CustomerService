"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M11 - RAG adapter 预留接口
功能变化：
1. 新增 RetrievalQuery 和 RetrievalResult，统一未来 RAG 检索边界。
2. 新增 RetrievalAdapter 协议，供本地知识库、宿主站知识库和向量检索框架复用。
3. 新增 LocalKnowledgeRetrievalAdapter，桥接当前本地 KnowledgeService。
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field


class RetrievalQuery(BaseModel):
    """统一检索请求。"""

    tenant_id: str
    query: str
    locale: str = "zh-CN"
    limit: int = Field(default=5, ge=1)
    filters: dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """统一检索结果。"""

    source_id: str
    source_type: str
    title: str
    content: str
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalAdapter(Protocol):
    """检索 adapter 协议。"""

    def retrieve(self, query: RetrievalQuery) -> list[RetrievalResult]:
        """执行检索并返回统一结果。"""


class LocalKnowledgeRetrievalAdapter:
    """当前本地 KnowledgeService 的 retrieval adapter。"""

    def __init__(self, knowledge_service) -> None:
        self.knowledge_service = knowledge_service

    def retrieve(self, query: RetrievalQuery) -> list[RetrievalResult]:
        entries = self.knowledge_service.search(
            tenant_id=query.tenant_id,
            query=query.query,
            limit=query.limit,
        )
        return [
            RetrievalResult(
                source_id=entry.id,
                source_type="local_knowledge",
                title=entry.title,
                content=entry.content,
                score=None,
                metadata={
                    "tenant_id": entry.tenant_id,
                    "tags": entry.tags,
                    "locale": query.locale,
                },
            )
            for entry in entries
        ]
