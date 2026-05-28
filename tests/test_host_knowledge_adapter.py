"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 6 - 宿主站知识库 Adapter
功能变化：
1. 新增宿主站知识库 HTTP Adapter 调用测试。
2. 新增 token 错误安全失败测试。
3. 新增宿主站超时时降级到本地知识库测试。
4. 新增 host 知识优先级高于 local 知识测试。
"""

import pytest

from src.customer_service.adapters.knowledge_host import (
    HostKnowledgeAuthError,
    HostKnowledgeClient,
    HostKnowledgeTimeoutError,
)
from src.customer_service.adapters.solosales import SoloSalesKnowledgeAdapter
from src.customer_service.knowledge.repository import InMemoryKnowledgeRepository
from src.customer_service.knowledge.service import KnowledgeService


class FakeResponse:
    """测试用 HTTP 响应对象。"""

    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        """返回 JSON 响应体。"""
        return self._payload


class FakeHttpClient:
    """测试用 HTTP client，记录请求参数并返回预置响应。"""

    def __init__(
        self,
        response: FakeResponse | None = None,
        error: Exception | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def post(self, url: str, json: dict, headers: dict, timeout: float) -> FakeResponse:
        """模拟 httpx.Client.post。"""
        self.calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def test_host_adapter_calls_solosales_knowledge_search_contract() -> None:
    """Adapter 应该按契约调用 /api/ai/knowledge/search 并解析已发布知识。"""
    http_client = FakeHttpClient(
        response=FakeResponse(
            200,
            {
                "success": True,
                "data": [
                    {
                        "id": "host-1",
                        "title": "SoloSales 退货政策",
                        "content": "签收后 7 天内可以退货。",
                        "tags": ["售后"],
                        "source": "solosales",
                    }
                ],
            },
        )
    )
    adapter = SoloSalesKnowledgeAdapter(
        search_url="https://shop.example.com/api/ai/knowledge/search",
        service_token="service-token",
        http_client=http_client,
    )

    results = adapter.search(tenant_id="tenant-a", query="退货", limit=3)

    assert len(results) == 1
    assert results[0].id == "host-1"
    assert results[0].source == "solosales"
    assert http_client.calls[0]["url"] == "https://shop.example.com/api/ai/knowledge/search"
    assert http_client.calls[0]["json"] == {"tenant_id": "tenant-a", "query": "退货", "limit": 3}
    assert http_client.calls[0]["headers"]["Authorization"] == "Bearer service-token"


def test_host_adapter_returns_safe_error_when_token_is_rejected() -> None:
    """宿主站返回 401/403 时，Adapter 应该抛出安全错误。"""
    adapter = SoloSalesKnowledgeAdapter(
        search_url="https://shop.example.com/api/ai/knowledge/search",
        service_token="bad-token",
        http_client=FakeHttpClient(
            response=FakeResponse(401, {"success": False, "error": "unauthorized"})
        ),
    )

    with pytest.raises(HostKnowledgeAuthError, match="unauthorized"):
        adapter.search(tenant_id="tenant-a", query="退货", limit=3)


def test_host_timeout_falls_back_to_local_knowledge() -> None:
    """宿主站超时时，组合 client 应该降级到本地知识库。"""
    local_service = KnowledgeService(repository=InMemoryKnowledgeRepository())
    local_entry = local_service.create_entry(
        tenant_id="tenant-a",
        title="本地退货政策",
        content="本地知识：7 天内可退货。",
        tags=["售后"],
    )
    local_service.publish_entry(tenant_id="tenant-a", entry_id=local_entry.id)

    host_adapter = SoloSalesKnowledgeAdapter(
        search_url="https://shop.example.com/api/ai/knowledge/search",
        service_token="service-token",
        http_client=FakeHttpClient(error=TimeoutError("timeout")),
    )
    client = HostKnowledgeClient(host_adapter=host_adapter, local_service=local_service)

    results = client.search(tenant_id="tenant-a", query="退货", limit=5)

    assert [entry.title for entry in results] == ["本地退货政策"]


def test_host_knowledge_has_priority_over_local_knowledge() -> None:
    """host 和 local 都有结果时，host 知识应该排在 local 前面。"""
    local_service = KnowledgeService(repository=InMemoryKnowledgeRepository())
    local_entry = local_service.create_entry(
        tenant_id="tenant-a",
        title="本地退货政策",
        content="本地知识：7 天内可退货。",
        tags=["售后"],
    )
    local_service.publish_entry(tenant_id="tenant-a", entry_id=local_entry.id)

    host_adapter = SoloSalesKnowledgeAdapter(
        search_url="https://shop.example.com/api/ai/knowledge/search",
        service_token="service-token",
        http_client=FakeHttpClient(
            response=FakeResponse(
                200,
                {
                    "success": True,
                    "data": [
                        {
                            "id": "host-1",
                            "title": "宿主站退货政策",
                            "content": "宿主站知识：7 天内可退货。",
                            "tags": ["售后"],
                        }
                    ],
                },
            )
        ),
    )
    client = HostKnowledgeClient(host_adapter=host_adapter, local_service=local_service)

    results = client.search(tenant_id="tenant-a", query="退货", limit=5)

    assert [entry.title for entry in results] == ["宿主站退货政策", "本地退货政策"]
    assert results[0].source == "host"


def test_timeout_error_type_is_exported_for_callers() -> None:
    """超时错误类型应该可供上层判断是否降级。"""
    assert issubclass(HostKnowledgeTimeoutError, TimeoutError)