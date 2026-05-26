"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增 KnowledgeService 学习镜像。
2. 支持创建、编辑、发布、归档知识条目。
3. 解释 tenant 隔离和关键词检索的基本实现。

学习说明：
service.py 是业务层：它不关心数据最终存在哪里，只通过 repository 接口读写。
这种分层能让测试使用内存仓库，生产环境未来换成数据库仓库。
"""

from __future__ import annotations

import re

from src.customer_service.knowledge.models import KnowledgeEntry, KnowledgeStatus
from src.customer_service.knowledge.repository import KnowledgeRepository


class KnowledgeNotFoundError(LookupError):
    """知识条目不存在或不属于当前 tenant 时抛出的异常。"""


class KnowledgeService:
    """
    本地知识库业务服务。

    学习说明：
    这里集中处理知识库生命周期和检索规则。
    API 层只负责 HTTP 输入输出，真正业务判断放在 service 层。
    """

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
        """
        在当前 tenant 的已发布知识中按关键词检索。

        学习说明：
        当前版本是简单关键词检索，不是向量检索。
        多关键词查询至少命中 2 个词，避免因为“天”这种单字就误召回不相关条目。
        """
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
        """读取知识条目，不存在时抛出业务异常。"""
        entry = self.repository.get(tenant_id=tenant_id, entry_id=entry_id)
        if entry is None:
            raise KnowledgeNotFoundError(f"knowledge entry not found: {entry_id}")
        return entry


def _tokenize(query: str) -> list[str]:
    """把查询按空白拆成关键词。"""
    return [part for part in re.split(r"\s+", query.strip()) if part]


def _score_entry(entry: KnowledgeEntry, query_terms: list[str]) -> int:
    """计算知识条目命中的关键词数量。"""
    searchable = " ".join([entry.title, entry.content, " ".join(entry.tags)]).lower()
    return sum(1 for term in query_terms if term.lower() in searchable)