"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 6 - 宿主站知识库 Adapter
功能变化：
1. 新增 HostKnowledgeEntry 学习镜像。
2. 新增 HostKnowledgeAdapter 协议和 HostKnowledgeClient 学习镜像。
3. 解释宿主站超时降级和 host 优先级策略。

学习说明：
宿主站知识库由 SoloSales 等独立站项目维护。
本服务只通过安全 HTTP Adapter 读取已发布知识，不直接连宿主站数据库。
这样可以降低数据泄露风险，也让本服务更容易接入不同独立站。
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, Field

from src.customer_service.knowledge.models import KnowledgeEntry
from src.customer_service.knowledge.service import KnowledgeService


class HostKnowledgeError(RuntimeError):
    """宿主站知识库读取失败时的基础异常。"""


class HostKnowledgeAuthError(HostKnowledgeError):
    """
    宿主站拒绝 token 或权限不足时抛出的异常。

    学习说明：
    认证失败不应该降级到本地知识库，否则可能掩盖配置错误。
    只有超时这类临时可恢复错误才适合降级。
    """


class HostKnowledgeTimeoutError(TimeoutError, HostKnowledgeError):
    """宿主站知识库请求超时时抛出的异常。"""


class HostKnowledgeEntry(BaseModel):
    """
    从宿主站读取到的知识条目。

    字段说明：
        id: 宿主站知识 id。
        title: 知识标题。
        content: 知识正文。
        tags: 标签。
        source: 来源，默认 host。
    """

    id: str
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    source: str = "host"


class HostKnowledgeAdapter(Protocol):
    """
    宿主站知识库 Adapter 接口。

    学习说明：
    Protocol 允许不同宿主站实现同一个 search 方法。
    SoloSales 是第一个实现，后续 Shopify、自建商城也可以实现同样接口。
    """

    def search(self, *, tenant_id: str, query: str, limit: int = 5) -> list[HostKnowledgeEntry]:
        """从宿主站检索已发布知识。"""


class HostKnowledgeClient:
    """
    组合宿主站知识库和本地知识库的检索入口。

    学习说明：
    host 优先是因为宿主站知识通常更贴近当前店铺真实业务。
    local 作为兜底，用于服务自身沉淀的通用客服知识。
    """

    def __init__(self, host_adapter: HostKnowledgeAdapter, local_service: KnowledgeService) -> None:
        self.host_adapter = host_adapter
        self.local_service = local_service

    def search(self, *, tenant_id: str, query: str, limit: int = 5) -> list[HostKnowledgeEntry]:
        """
        优先检索 host 知识；host 超时时降级到 local 知识。

        调试建议：
            如果结果只有 local，检查 host 是否超时。
            如果认证失败，不会降级，应该检查 service token。
        """
        local_results = self.local_service.search(tenant_id=tenant_id, query=query, limit=limit)
        try:
            host_results = self.host_adapter.search(tenant_id=tenant_id, query=query, limit=limit)
        except HostKnowledgeTimeoutError:
            return [_local_to_host_entry(entry) for entry in local_results[:limit]]

        combined = [*host_results, *[_local_to_host_entry(entry) for entry in local_results]]
        return combined[:limit]


def _local_to_host_entry(entry: KnowledgeEntry) -> HostKnowledgeEntry:
    """把本地 KnowledgeEntry 转成统一的 HostKnowledgeEntry。"""
    return HostKnowledgeEntry(
        id=entry.id,
        title=entry.title,
        content=entry.content,
        tags=entry.tags,
        source="local",
    )