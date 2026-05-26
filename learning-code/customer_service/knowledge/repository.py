"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增 KnowledgeRepository 学习镜像。
2. 新增 InMemoryKnowledgeRepository 学习镜像。
3. 解释仓库层如何隔离存储实现。

学习说明：
repository.py 负责“数据怎么存、怎么取”。
当前版本用内存字典，后续可以替换为 SQLite、PostgreSQL、Redis 或向量数据库，
而 service.py 的业务逻辑可以尽量不改。
"""

from __future__ import annotations

from typing import Protocol

from src.customer_service.knowledge.models import KnowledgeEntry


class KnowledgeRepository(Protocol):
    """
    知识库仓库接口。

    学习说明：
    Protocol 表示“只要对象实现了这些方法，就可以被当成 KnowledgeRepository 使用”。
    这有利于后续把内存仓库替换成数据库仓库。
    """

    def save(self, entry: KnowledgeEntry) -> KnowledgeEntry:
        """保存知识条目。"""

    def get(self, tenant_id: str, entry_id: str) -> KnowledgeEntry | None:
        """按 tenant 和条目 id 获取知识条目。"""

    def list_by_tenant(self, tenant_id: str) -> list[KnowledgeEntry]:
        """列出某个 tenant 下的全部知识条目。"""


class InMemoryKnowledgeRepository:
    """
    内存知识库仓库，适合测试和开发阶段使用。

    学习说明：
    这里用 `(tenant_id, entry_id)` 作为字典 key，确保不同 tenant 下即使 entry_id 相同也不会互相覆盖。
    """

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], KnowledgeEntry] = {}

    def save(self, entry: KnowledgeEntry) -> KnowledgeEntry:
        """保存或覆盖一条知识。"""
        self._entries[(entry.tenant_id, entry.id)] = entry
        return entry

    def get(self, tenant_id: str, entry_id: str) -> KnowledgeEntry | None:
        """只读取当前 tenant 下的指定条目。"""
        return self._entries.get((tenant_id, entry_id))

    def list_by_tenant(self, tenant_id: str) -> list[KnowledgeEntry]:
        """返回当前 tenant 的全部知识条目。"""
        return [entry for (entry_tenant_id, _), entry in self._entries.items() if entry_tenant_id == tenant_id]