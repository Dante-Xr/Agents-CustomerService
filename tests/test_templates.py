"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 7 - 回复模板系统
功能变化：
1. 新增 exact_reply 模板渲染测试。
2. 新增必需字段缺失时追问模板测试。
3. 新增 denylist 字段导致模板发布失败测试。
4. 新增 locale 和 tenant 匹配测试。
"""

import pytest

from src.customer_service.security.field_policy import FieldPolicyError
from src.customer_service.templates.models import TemplateStatus, TemplateType
from src.customer_service.templates.renderer import render_template
from src.customer_service.templates.service import InMemoryTemplateRepository, TemplateService


def create_service() -> TemplateService:
    """创建使用内存仓库的模板服务。"""
    return TemplateService(
        repository=InMemoryTemplateRepository(),
        allowlist_fields={"tenant_id", "order_id", "order_status", "customer_name", "locale"},
        denylist_fields={"api_key", "password", "payment_card"},
    )


def test_exact_reply_renders_when_required_fields_are_present() -> None:
    """exact_reply 字段齐全时应该直接返回渲染结果。"""
    service = create_service()
    template = service.create_template(
        tenant_id="tenant-a",
        locale="zh-CN",
        intent="order_status",
        template_type=TemplateType.EXACT_REPLY,
        content="您好 {{ customer_name }}，您的订单 {{ order_id }} 当前状态是 {{ order_status }}。",
        required_fields={"customer_name", "order_id", "order_status"},
        fallback_content="请提供订单号后我帮您查询。",
    )
    service.publish_template(template.id)

    rendered = service.render_exact_reply(
        tenant_id="tenant-a",
        locale="zh-CN",
        intent="order_status",
        context={"customer_name": "张三", "order_id": "A1001", "order_status": "已发货"},
    )

    assert rendered.answer == "您好 张三，您的订单 A1001 当前状态是 已发货。"
    assert rendered.missing_fields == set()
    assert rendered.template_id == template.id


def test_missing_required_fields_returns_followup_template() -> None:
    """必需字段缺失时应该返回追问模板，而不是调用 LLM。"""
    service = create_service()
    template = service.create_template(
        tenant_id="tenant-a",
        locale="zh-CN",
        intent="order_status",
        template_type=TemplateType.EXACT_REPLY,
        content="订单 {{ order_id }} 当前状态是 {{ order_status }}。",
        required_fields={"order_id", "order_status"},
        fallback_content="请提供订单号后我帮您查询。",
    )
    service.publish_template(template.id)

    rendered = service.render_exact_reply(
        tenant_id="tenant-a",
        locale="zh-CN",
        intent="order_status",
        context={"order_status": "已发货"},
    )

    assert rendered.answer == "请提供订单号后我帮您查询。"
    assert rendered.missing_fields == {"order_id"}
    assert rendered.llm_used is False


def test_template_publish_fails_when_denylist_field_is_used() -> None:
    """模板引用 denylist 字段时发布应该失败。"""
    service = create_service()
    template = service.create_template(
        tenant_id="tenant-a",
        locale="zh-CN",
        intent="debug",
        template_type=TemplateType.EXACT_REPLY,
        content="调试密钥 {{ api_key }}",
        required_fields={"api_key"},
        fallback_content="无法提供该信息。",
    )

    with pytest.raises(FieldPolicyError, match="api_key"):
        service.publish_template(template.id)


def test_locale_and_tenant_must_match_published_template() -> None:
    """模板检索应该同时匹配 tenant、locale 和 intent。"""
    service = create_service()
    zh_template = service.create_template(
        tenant_id="tenant-a",
        locale="zh-CN",
        intent="thanks",
        template_type=TemplateType.EXACT_REPLY,
        content="不用谢，祝您购物愉快。",
        required_fields=set(),
        fallback_content="不用谢。",
    )
    en_template = service.create_template(
        tenant_id="tenant-a",
        locale="en-US",
        intent="thanks",
        template_type=TemplateType.EXACT_REPLY,
        content="You are welcome.",
        required_fields=set(),
        fallback_content="You are welcome.",
    )
    other_tenant_template = service.create_template(
        tenant_id="tenant-b",
        locale="zh-CN",
        intent="thanks",
        template_type=TemplateType.EXACT_REPLY,
        content="tenant-b 的回复。",
        required_fields=set(),
        fallback_content="不用谢。",
    )
    service.publish_template(zh_template.id)
    service.publish_template(en_template.id)
    service.publish_template(other_tenant_template.id)

    rendered = service.render_exact_reply(
        tenant_id="tenant-a",
        locale="en-US",
        intent="thanks",
        context={},
    )

    assert rendered.answer == "You are welcome."
    assert rendered.template_id == en_template.id


def test_render_template_replaces_double_brace_variables() -> None:
    """底层渲染器应该替换 {{ field }} 变量。"""
    rendered = render_template(
        "订单 {{ order_id }} 已{{ order_status }}",
        {"order_id": "A1001", "order_status": "发货"},
    )
    assert rendered == "订单 A1001 已发货"


def test_created_template_starts_as_draft() -> None:
    """新建模板默认应该是草稿状态。"""
    service = create_service()
    template = service.create_template(
        tenant_id="tenant-a",
        locale="zh-CN",
        intent="thanks",
        template_type=TemplateType.EXACT_REPLY,
        content="不用谢。",
        required_fields=set(),
        fallback_content="不用谢。",
    )

    assert template.status == TemplateStatus.DRAFT
