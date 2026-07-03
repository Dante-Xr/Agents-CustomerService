"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M11 - RAG adapter 预留接口
功能变化：
1. 测试统一 retrieval result 结构。
2. 测试本地知识库 adapter 边界。
3. 确认本阶段不引入 LlamaIndex / Haystack 运行时依赖。
"""

from pathlib import Path

from src.customer_service.knowledge.repository import InMemoryKnowledgeRepository
from src.customer_service.knowledge.retrieval import (
    LocalKnowledgeRetrievalAdapter,
    RetrievalQuery,
    RetrievalResult,
)
from src.customer_service.knowledge.service import KnowledgeService


def test_retrieval_result_has_stable_rag_fields() -> None:
    """v0.2.4: retrieval result 应包含未来 RAG adapter 共用字段。"""
    result = RetrievalResult(
        source_id="knowledge-1",
        source_type="local_knowledge",
        title="退款政策",
        content="支持 7 天无理由退货。",
        score=0.9,
        metadata={"tenant_id": "tenant-a"},
    )

    assert result.model_dump()["source_type"] == "local_knowledge"
    assert result.score == 0.9
    assert result.metadata["tenant_id"] == "tenant-a"


def test_local_knowledge_retrieval_adapter_returns_unified_results() -> None:
    """v0.2.4: 本地知识库应可通过统一 retrieval adapter 返回结果。"""
    repository = InMemoryKnowledgeRepository()
    service = KnowledgeService(repository)
    entry = service.create_entry(
        tenant_id="tenant-a",
        title="品牌理念",
        content="我们坚持长期主义。",
        tags=["brand"],
    )
    service.publish_entry(tenant_id="tenant-a", entry_id=entry.id)
    adapter = LocalKnowledgeRetrievalAdapter(service)

    results = adapter.retrieve(
        RetrievalQuery(tenant_id="tenant-a", query="品牌理念", locale="zh-CN", limit=3)
    )

    assert len(results) == 1
    assert results[0].source_id == entry.id
    assert results[0].source_type == "local_knowledge"
    assert results[0].content == "我们坚持长期主义。"


def test_vector_rag_frameworks_are_not_added_in_v024() -> None:
    """v0.2.4: 本阶段只预留 RAG adapter，不引入 LlamaIndex / Haystack。"""
    pyproject = Path("pyproject.toml").read_text(encoding="utf-8").lower()

    assert "llama-index" not in pyproject
    assert "llamaindex" not in pyproject
    assert "haystack" not in pyproject
