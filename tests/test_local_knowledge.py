"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 5 - 本地知识库
功能变化：
1. 新增本地知识条目创建、编辑、发布、归档测试。
2. 新增未发布知识不可检索测试。
3. 新增 tenant 隔离测试。
4. 新增关键词检索相关性测试。
"""

from src.customer_service.knowledge.models import KnowledgeStatus
from src.customer_service.knowledge.repository import InMemoryKnowledgeRepository
from src.customer_service.knowledge.service import KnowledgeService


def create_service() -> KnowledgeService:
    """创建使用内存仓库的知识库服务。"""
    return KnowledgeService(repository=InMemoryKnowledgeRepository())


def test_can_create_edit_publish_and_archive_knowledge_entry() -> None:
    """知识条目应该支持创建、编辑、发布和归档。"""
    service = create_service()

    entry = service.create_entry(
        tenant_id="tenant-a",
        title="退货政策",
        content="商品签收后 7 天内可以申请无理由退货。",
        tags=["售后", "退货"],
    )
    assert entry.status == KnowledgeStatus.DRAFT

    updated = service.update_entry(
        tenant_id="tenant-a",
        entry_id=entry.id,
        title="退换货政策",
        content="商品签收后 7 天内可以申请退货或换货。",
        tags=["售后", "退换货"],
    )
    assert updated.title == "退换货政策"
    assert updated.tags == ["售后", "退换货"]

    published = service.publish_entry(tenant_id="tenant-a", entry_id=entry.id)
    assert published.status == KnowledgeStatus.PUBLISHED

    archived = service.archive_entry(tenant_id="tenant-a", entry_id=entry.id)
    assert archived.status == KnowledgeStatus.ARCHIVED


def test_unpublished_knowledge_is_not_searchable() -> None:
    """草稿知识不应该出现在聊天检索结果中。"""
    service = create_service()
    service.create_entry(
        tenant_id="tenant-a",
        title="配送说明",
        content="满 99 元包邮。",
        tags=["物流"],
    )

    assert service.search(tenant_id="tenant-a", query="包邮") == []


def test_tenant_isolation_when_searching_knowledge() -> None:
    """tenant-a 不应该检索到 tenant-b 的知识条目。"""
    service = create_service()
    entry = service.create_entry(
        tenant_id="tenant-b",
        title="会员折扣",
        content="黑金会员可以享受专属折扣。",
        tags=["会员"],
    )
    service.publish_entry(tenant_id="tenant-b", entry_id=entry.id)

    assert service.search(tenant_id="tenant-a", query="黑金会员") == []


def test_keyword_search_returns_relevant_published_entries() -> None:
    """关键词检索应该返回相关的已发布知识。"""
    service = create_service()
    return_entry = service.create_entry(
        tenant_id="tenant-a",
        title="退货政策",
        content="签收后 7 天内可以申请退货。",
        tags=["售后", "退货"],
    )
    shipping_entry = service.create_entry(
        tenant_id="tenant-a",
        title="物流时效",
        content="普通快递预计 3 到 5 天送达。",
        tags=["物流"],
    )
    service.publish_entry(tenant_id="tenant-a", entry_id=return_entry.id)
    service.publish_entry(tenant_id="tenant-a", entry_id=shipping_entry.id)

    results = service.search(tenant_id="tenant-a", query="退货 7 天", limit=5)

    assert [entry.id for entry in results] == [return_entry.id]


def test_archived_knowledge_is_not_searchable() -> None:
    """归档知识不应该出现在聊天检索结果中。"""
    service = create_service()
    entry = service.create_entry(
        tenant_id="tenant-a",
        title="优惠券规则",
        content="优惠券不能叠加使用。",
        tags=["优惠券"],
    )
    service.publish_entry(tenant_id="tenant-a", entry_id=entry.id)
    service.archive_entry(tenant_id="tenant-a", entry_id=entry.id)

    assert service.search(tenant_id="tenant-a", query="优惠券") == []