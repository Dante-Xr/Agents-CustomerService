"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增 KnowledgeService 本地知识库服务。
2. 支持创建、编辑、发布、归档知识条目。
3. 支持 tenant 隔离和已发布知识关键词检索。
"""

from __future__ import annotations

import re

from src.customer_service.knowledge.models import KnowledgeEntry, KnowledgeStatus
from src.customer_service.knowledge.repository import KnowledgeRepository


class KnowledgeNotFoundError(LookupError):
    """知识条目不存在或不属于当前 tenant 时抛出的异常。"""


class KnowledgeService:
    """本地知识库业务服务。"""

    def __init__(self, repository: KnowledgeRepository) -> None:
        self.repository = repository

    def create_entry(
        self,
        *,
        tenant_id: str,
        title: str,
        content: str,
        tags: list[str] | None = None,
    ) -> KnowledgeEntry:
        """创建草稿知识条目。"""
        entry = KnowledgeEntry(
            tenant_id=tenant_id,
            title=title,
            content=content,
            tags=tags or [],
        )
        return self.repository.save(entry)

    def update_entry(
        self,
        *,
        tenant_id: str,
        entry_id: str,
        title: str,
        content: str,
        tags: list[str] | None = None,
    ) -> KnowledgeEntry:
        """更新知识条目的标题、正文和标签。"""
        entry = self._require_entry(tenant_id=tenant_id, entry_id=entry_id)
        return self.repository.save(entry.update(title=title, content=content, tags=tags or []))

    def publish_entry(self, *, tenant_id: str, entry_id: str) -> KnowledgeEntry:
        """发布知识条目，使其进入聊天检索范围。"""
        entry = self._require_entry(tenant_id=tenant_id, entry_id=entry_id)
        return self.repository.save(entry.publish())

    def archive_entry(self, *, tenant_id: str, entry_id: str) -> KnowledgeEntry:
        """归档知识条目，使其退出聊天检索范围。"""
        entry = self._require_entry(tenant_id=tenant_id, entry_id=entry_id)
        return self.repository.save(entry.archive())

    def search(self, *, tenant_id: str, query: str, limit: int = 5) -> list[KnowledgeEntry]:
        """在当前 tenant 的已发布知识中按关键词检索。"""
        query_terms = _tokenize(query)
        if not query_terms:
            return []

        scored: list[tuple[int, KnowledgeEntry]] = []
        for entry in self.repository.list_by_tenant(tenant_id):
            if entry.status != KnowledgeStatus.PUBLISHED:
                continue
            score = _score_entry(entry, query_terms)
            min_score = 2 if len(query_terms) > 1 else 1
            if score >= min_score:
                scored.append((score, entry))

        scored.sort(key=lambda item: (-item[0], item[1].updated_at), reverse=False)
        return [entry for _, entry in scored[:limit]]

    def _require_entry(self, *, tenant_id: str, entry_id: str) -> KnowledgeEntry:
        entry = self.repository.get(tenant_id=tenant_id, entry_id=entry_id)
        if entry is None:
            raise KnowledgeNotFoundError(f"knowledge entry not found: {entry_id}")
        return entry


def _tokenize(query: str) -> list[str]:
    return [part for part in re.split(r"\s+", query.strip()) if part]


def _score_entry(entry: KnowledgeEntry, query_terms: list[str]) -> int:
    searchable = " ".join([entry.title, entry.content, " ".join(entry.tags)]).lower()
    return sum(1 for term in query_terms if term.lower() in searchable)