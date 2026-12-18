"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增本地知识库管理 API 路由骨架。
2. 提供创建、发布、归档和检索接口示例。
3. 当前阶段使用内存仓库，后续可替换为持久化仓库。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.customer_service.knowledge.models import KnowledgeEntry
from src.customer_service.knowledge.repository import InMemoryKnowledgeRepository
from src.customer_service.knowledge.service import KnowledgeNotFoundError, KnowledgeService
from src.customer_service.security.context import require_admin_auth

router = APIRouter(
    prefix="/v1/admin/knowledge",
    tags=["admin-knowledge"],
    dependencies=[Depends(require_admin_auth)],
)
_service = KnowledgeService(repository=InMemoryKnowledgeRepository())


class KnowledgeEntryCreateRequest(BaseModel):
    """创建知识条目的请求体。"""

    tenant_id: str
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)


@router.post("", response_model=KnowledgeEntry)
def create_knowledge_entry(request: KnowledgeEntryCreateRequest) -> KnowledgeEntry:
    """创建本地知识库草稿条目。"""
    return _service.create_entry(
        tenant_id=request.tenant_id,
        title=request.title,
        content=request.content,
        tags=request.tags,
    )


@router.post("/{tenant_id}/{entry_id}/publish", response_model=KnowledgeEntry)
def publish_knowledge_entry(tenant_id: str, entry_id: str) -> KnowledgeEntry:
    """发布本地知识库条目。"""
    try:
        return _service.publish_entry(tenant_id=tenant_id, entry_id=entry_id)
    except KnowledgeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{tenant_id}/{entry_id}/archive", response_model=KnowledgeEntry)
def archive_knowledge_entry(tenant_id: str, entry_id: str) -> KnowledgeEntry:
    """归档本地知识库条目。"""
    try:
        return _service.archive_entry(tenant_id=tenant_id, entry_id=entry_id)
    except KnowledgeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{tenant_id}/search", response_model=list[KnowledgeEntry])
def search_knowledge_entries(tenant_id: str, query: str, limit: int = 5) -> list[KnowledgeEntry]:
    """检索当前 tenant 的已发布本地知识。"""
    return _service.search(tenant_id=tenant_id, query=query, limit=limit)
