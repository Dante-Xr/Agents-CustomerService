"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增知识库仓库协议 KnowledgeRepository。
2. 新增内存仓库 InMemoryKnowledgeRepository。
3. 支持按 tenant 和条目 id 读取、保存和列出知识条目。
"""

from __future__ import annotations

from typing import Protocol

from src.customer_service.knowledge.models import KnowledgeEntry


class KnowledgeRepository(Protocol):
    """知识库仓库接口。"""

    def save(self, entry: KnowledgeEntry) -> KnowledgeEntry:
        """保存知识条目。"""

    def get(self, tenant_id: str, entry_id: str) -> KnowledgeEntry | None:
        """按 tenant 和条目 id 获取知识条目。"""

    def list_by_tenant(self, tenant_id: str) -> list[KnowledgeEntry]:
        """列出某个 tenant 下的全部知识条目。"""


class InMemoryKnowledgeRepository:
    """内存知识库仓库，适合测试和开发阶段使用。"""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], KnowledgeEntry] = {}

    def save(self, entry: KnowledgeEntry) -> KnowledgeEntry:
        self._entries[(entry.tenant_id, entry.id)] = entry
        return entry

    def get(self, tenant_id: str, entry_id: str) -> KnowledgeEntry | None:
        return self._entries.get((tenant_id, entry_id))

    def list_by_tenant(self, tenant_id: str) -> list[KnowledgeEntry]:
        return [
            entry
            for (entry_tenant_id, _), entry in self._entries.items()
            if entry_tenant_id == tenant_id
        ]