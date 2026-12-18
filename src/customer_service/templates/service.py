"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 7 - 回复模板系统
功能变化：
1. 新增模板内存仓库 InMemoryTemplateRepository。
2. 新增 TemplateService，支持创建、发布、归档和 exact_reply 渲染。
3. 发布时校验 allowlist / denylist 字段策略。
4. 渲染时按 tenant、locale、intent 匹配已发布模板。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from src.customer_service.security.field_policy import validate_template_fields
from src.customer_service.templates.models import (
    RenderedTemplate,
    ReplyTemplate,
    TemplateStatus,
    TemplateType,
)
from src.customer_service.templates.renderer import extract_template_fields, render_template


class TemplateNotFoundError(LookupError):
    """模板不存在时抛出的异常。"""


class TemplateRepository(Protocol):
    """模板仓库接口。"""

    def save(self, template: ReplyTemplate) -> ReplyTemplate:
        """保存模板。"""

    def get(self, template_id: str) -> ReplyTemplate | None:
        """按 id 获取模板。"""

    def list_by_tenant(self, tenant_id: str) -> list[ReplyTemplate]:
        """仅列出指定租户的模板。"""


class InMemoryTemplateRepository:
    """内存模板仓库，适合测试和开发阶段使用。"""

    def __init__(self) -> None:
        self._templates: dict[str, ReplyTemplate] = {}

    def save(self, template: ReplyTemplate) -> ReplyTemplate:
        self._templates[template.id] = template
        return template

    def get(self, template_id: str) -> ReplyTemplate | None:
        return self._templates.get(template_id)

    def list_all(self) -> list[ReplyTemplate]:
        return list(self._templates.values())

    def list_by_tenant(self, tenant_id: str) -> list[ReplyTemplate]:
        """限定租户，保持内存仓库的插入顺序。"""
        return [
            template for template in self._templates.values() if template.tenant_id == tenant_id
        ]


class TemplateService:
    """回复模板业务服务。"""

    def __init__(
        self,
        *,
        repository: TemplateRepository,
        allowlist_fields: set[str],
        denylist_fields: set[str],
    ) -> None:
        self.repository = repository
        self.allowlist_fields = allowlist_fields
        self.denylist_fields = denylist_fields

    def create_template(
        self,
        *,
        tenant_id: str,
        locale: str,
        intent: str,
        template_type: TemplateType,
        content: str,
        required_fields: set[str],
        fallback_content: str,
    ) -> ReplyTemplate:
        """创建草稿模板。"""
        template = ReplyTemplate(
            tenant_id=tenant_id,
            locale=locale,
            intent=intent,
            template_type=template_type,
            content=content,
            required_fields=required_fields,
            fallback_content=fallback_content,
        )
        return self.repository.save(template)

    def publish_template(self, template_id: str) -> ReplyTemplate:
        """发布模板，并校验模板字段安全策略。"""
        template = self._require_template(template_id)
        used_fields = extract_template_fields(template.content) | template.required_fields
        validate_template_fields(
            used_fields=used_fields,
            allowlist_fields=self.allowlist_fields,
            denylist_fields=self.denylist_fields,
        )
        return self.repository.save(template.publish())

    def archive_template(self, template_id: str) -> ReplyTemplate:
        """归档模板。"""
        template = self._require_template(template_id)
        return self.repository.save(template.archive())

    def render_exact_reply(
        self,
        *,
        tenant_id: str,
        locale: str,
        intent: str,
        context: Mapping[str, object],
    ) -> RenderedTemplate:
        """匹配已发布 exact_reply 模板并渲染回复。"""
        template = self._find_published_template(
            tenant_id=tenant_id,
            locale=locale,
            intent=intent,
            template_type=TemplateType.EXACT_REPLY,
        )
        if template is None:
            return RenderedTemplate(answer="", template_id=None, llm_used=False)

        missing_fields = {field for field in template.required_fields if not context.get(field)}
        if missing_fields:
            return RenderedTemplate(
                answer=template.fallback_content,
                template_id=template.id,
                missing_fields=missing_fields,
                llm_used=False,
            )

        return RenderedTemplate(
            answer=render_template(template.content, context),
            template_id=template.id,
            missing_fields=set(),
            llm_used=False,
        )

    def _find_published_template(
        self,
        *,
        tenant_id: str,
        locale: str,
        intent: str,
        template_type: TemplateType,
    ) -> ReplyTemplate | None:
        for template in self.repository.list_by_tenant(tenant_id):
            if (
                template.tenant_id == tenant_id
                and template.locale == locale
                and template.intent == intent
                and template.template_type == template_type
                and template.status == TemplateStatus.PUBLISHED
            ):
                return template
        return None

    def _require_template(self, template_id: str) -> ReplyTemplate:
        template = self.repository.get(template_id)
        if template is None:
            raise TemplateNotFoundError(f"template not found: {template_id}")
        return template
