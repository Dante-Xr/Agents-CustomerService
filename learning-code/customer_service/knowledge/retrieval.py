"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M11 - RAG adapter 预留接口
功能变化：
1. 新增 RAG retrieval 边界学习镜像。
2. 解释 RetrievalQuery、RetrievalResult、RetrievalAdapter 的职责。
3. 桥接当前本地 KnowledgeService，预留 LlamaIndex / Haystack adapter。
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field


class RetrievalQuery(BaseModel):
    """
    统一检索请求。

    学习说明：
    不管后端是本地关键词检索、宿主站 API、LlamaIndex 还是 Haystack，
    上层 Agent 都应该用同一种查询结构调用。
    """

    tenant_id: str
    query: str
    locale: str = "zh-CN"
    limit: int = Field(default=5, ge=1)
    filters: dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """
    统一检索结果。

    学习说明：
    RAG 的关键是把检索结果和生成模型分开。检索结果至少要包含来源 id、来源类型、
    标题、正文、分数和元数据，方便后续引用来源和排查召回质量。
    """

    source_id: str
    source_type: str
    title: str
    content: str
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalAdapter(Protocol):
    """
    检索 adapter 协议。

    学习说明：
    Protocol 让不同检索框架实现同一方法：retrieve(query)。
    Agent 不需要知道底层是关键词检索还是向量检索。
    """

    def retrieve(self, query: RetrievalQuery) -> list[RetrievalResult]:
        """执行检索并返回统一结果。"""


class LocalKnowledgeRetrievalAdapter:
    """
    当前本地 KnowledgeService 的 retrieval adapter。

    学习说明：
    这是把现有知识库服务接入统一 RAG 边界的桥接层。
    后续如果接 LlamaIndex/Haystack，可以新增另一个 adapter，不需要重写 Agent。
    """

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
