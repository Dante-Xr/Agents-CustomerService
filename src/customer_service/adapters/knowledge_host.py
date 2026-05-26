"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 6 - 宿主站知识库 Adapter
功能变化：
1. 新增 HostKnowledgeEntry 宿主站知识条目模型。
2. 新增 HostKnowledgeAdapter 协议和 HostKnowledgeClient 组合检索入口。
3. 支持宿主站超时时降级到本地知识库。
4. 保证 host 知识优先级高于 local 知识。
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, Field

from src.customer_service.knowledge.models import KnowledgeEntry
from src.customer_service.knowledge.service import KnowledgeService


class HostKnowledgeError(RuntimeError):
    """宿主站知识库读取失败时的基础异常。"""


class HostKnowledgeAuthError(HostKnowledgeError):
    """宿主站拒绝 token 或权限不足时抛出的异常。"""


class HostKnowledgeTimeoutError(TimeoutError, HostKnowledgeError):
    """宿主站知识库请求超时时抛出的异常。"""


class HostKnowledgeEntry(BaseModel):
    """从宿主站读取到的知识条目。"""

    id: str
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    source: str = "host"


class HostKnowledgeAdapter(Protocol):
    """宿主站知识库 Adapter 接口。"""

    def search(self, *, tenant_id: str, query: str, limit: int = 5) -> list[HostKnowledgeEntry]:
        """从宿主站检索已发布知识。"""


class HostKnowledgeClient:
    """组合宿主站知识库和本地知识库的检索入口。"""

    def __init__(self, host_adapter: HostKnowledgeAdapter, local_service: KnowledgeService) -> None:
        self.host_adapter = host_adapter
        self.local_service = local_service

    def search(self, *, tenant_id: str, query: str, limit: int = 5) -> list[HostKnowledgeEntry]:
        """优先检索 host 知识；host 超时时降级到 local 知识。"""
        local_results = self.local_service.search(tenant_id=tenant_id, query=query, limit=limit)
        try:
            host_results = self.host_adapter.search(tenant_id=tenant_id, query=query, limit=limit)
        except HostKnowledgeTimeoutError:
            return [_local_to_host_entry(entry) for entry in local_results[:limit]]

        combined = [*host_results, *[_local_to_host_entry(entry) for entry in local_results]]
        return combined[:limit]


def _local_to_host_entry(entry: KnowledgeEntry) -> HostKnowledgeEntry:
    return HostKnowledgeEntry(
        id=entry.id,
        title=entry.title,
        content=entry.content,
        tags=entry.tags,
        source="local",
    )