"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 6 - 宿主站知识库 Adapter
功能变化：
1. 新增 SoloSalesKnowledgeAdapter。
2. 按契约调用宿主站 /api/ai/knowledge/search。
3. 将宿主站 401/403 转为 HostKnowledgeAuthError。
4. 将请求超时转为 HostKnowledgeTimeoutError，供上层降级处理。
"""

from __future__ import annotations

from typing import Any, Protocol

from src.customer_service.adapters.knowledge_host import (
    HostKnowledgeAuthError,
    HostKnowledgeEntry,
    HostKnowledgeError,
    HostKnowledgeTimeoutError,
)


class HttpClient(Protocol):
    """SoloSales Adapter 需要的最小 HTTP client 接口。"""

    def post(self, url: str, json: dict, headers: dict, timeout: float):
        """发送 POST 请求。"""


class SoloSalesKnowledgeAdapter:
    """通过 SoloSales 安全代理读取宿主站已发布知识库。"""

    def __init__(
        self,
        *,
        search_url: str,
        service_token: str,
        http_client: HttpClient | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.search_url = search_url
        self.service_token = service_token
        self.http_client = http_client or _create_default_http_client()
        self.timeout_seconds = timeout_seconds

    def search(self, *, tenant_id: str, query: str, limit: int = 5) -> list[HostKnowledgeEntry]:
        """调用 SoloSales /api/ai/knowledge/search 并返回宿主站知识条目。"""
        try:
            response = self.http_client.post(
                self.search_url,
                json={"tenant_id": tenant_id, "query": query, "limit": limit},
                headers={"Authorization": f"Bearer {self.service_token}"},
                timeout=self.timeout_seconds,
            )
        except TimeoutError as exc:
            raise HostKnowledgeTimeoutError("host knowledge search timeout") from exc

        if response.status_code in {401, 403}:
            raise HostKnowledgeAuthError("host knowledge unauthorized")
        if response.status_code >= 400:
            raise HostKnowledgeError(f"host knowledge request failed: {response.status_code}")

        payload = response.json()
        if not payload.get("success", False):
            raise HostKnowledgeError("host knowledge response is not successful")

        return [_parse_host_entry(item) for item in payload.get("data", [])]


def _parse_host_entry(item: dict[str, Any]) -> HostKnowledgeEntry:
    return HostKnowledgeEntry(
        id=str(item["id"]),
        title=str(item["title"]),
        content=str(item["content"]),
        tags=list(item.get("tags", [])),
        source=str(item.get("source", "host")),
    )


def _create_default_http_client():
    try:
        import httpx
    except ModuleNotFoundError as exc:
        raise HostKnowledgeError("missing dependency for host knowledge adapter: httpx") from exc
    return httpx.Client()