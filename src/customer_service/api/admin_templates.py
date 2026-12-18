"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 7 - 回复模板系统
功能变化：
1. 新增回复模板管理 API 骨架。
2. 提供创建、发布、归档接口示例。
3. 当前阶段使用内存仓库，后续可替换为持久化仓库。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.customer_service.security.context import require_admin_auth
from src.customer_service.security.field_policy import FieldPolicyError
from src.customer_service.templates.models import ReplyTemplate, TemplateType
from src.customer_service.templates.service import (
    InMemoryTemplateRepository,
    TemplateNotFoundError,
    TemplateService,
)

router = APIRouter(
    prefix="/v1/admin/templates",
    tags=["admin-templates"],
    dependencies=[Depends(require_admin_auth)],
)
_service = TemplateService(
    repository=InMemoryTemplateRepository(),
    allowlist_fields={"tenant_id", "locale", "order_id", "order_status", "customer_name"},
    denylist_fields={"password", "api_key", "payment_card", "access_token", "refresh_token"},
)


class TemplateCreateRequest(BaseModel):
    """创建模板请求体。"""

    tenant_id: str
    locale: str = "zh-CN"
    intent: str
    template_type: TemplateType = TemplateType.EXACT_REPLY
    content: str
    required_fields: set[str] = Field(default_factory=set)
    fallback_content: str


@router.post("", response_model=ReplyTemplate)
def create_template(request: TemplateCreateRequest) -> ReplyTemplate:
    """创建草稿模板。"""
    return _service.create_template(
        tenant_id=request.tenant_id,
        locale=request.locale,
        intent=request.intent,
        template_type=request.template_type,
        content=request.content,
        required_fields=request.required_fields,
        fallback_content=request.fallback_content,
    )


@router.post("/{template_id}/publish", response_model=ReplyTemplate)
def publish_template(template_id: str) -> ReplyTemplate:
    """发布模板。"""
    try:
        return _service.publish_template(template_id)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FieldPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{template_id}/archive", response_model=ReplyTemplate)
def archive_template(template_id: str) -> ReplyTemplate:
    """归档模板。"""
    try:
        return _service.archive_template(template_id)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
