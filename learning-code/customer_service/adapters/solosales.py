"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 6 - 宿主站知识库 Adapter
功能变化：
1. 新增 SoloSalesKnowledgeAdapter 学习镜像。
2. 解释 /api/ai/knowledge/search 契约调用。
3. 解释 token 错误、超时和普通 HTTP 错误的处理方式。

学习说明：
SoloSales Adapter 是 CustomerService 接入独立站的第一层边界。
它只调用宿主站开放的安全 API，不读取宿主站数据库，也不信任客户端传来的身份字段。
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
    """
    SoloSales Adapter 需要的最小 HTTP client 接口。

    学习说明：
    使用 Protocol 后，测试可以传入 FakeHttpClient，生产可以使用 httpx.Client。
    这让测试不需要真实网络请求。
    """

    def post(self, url: str, json: dict, headers: dict, timeout: float):
        """发送 POST 请求。"""


class SoloSalesKnowledgeAdapter:
    """
    通过 SoloSales 安全代理读取宿主站已发布知识库。

    参数：
        search_url: SoloSales 的 /api/ai/knowledge/search URL。
        service_token: 服务间认证 token。
        http_client: 可替换 HTTP client，测试时传 FakeHttpClient。
        timeout_seconds: 请求超时时间。
    """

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
        """
        调用 SoloSales /api/ai/knowledge/search 并返回宿主站知识条目。

        调试建议：
            1. 401/403 优先检查 service_token。
            2. 超时优先检查 SoloSales API 是否可访问。
            3. success=false 表示宿主站业务层拒绝或失败。
        """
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
    """把 SoloSales 响应 item 转成统一知识条目。"""
    return HostKnowledgeEntry(
        id=str(item["id"]),
        title=str(item["title"]),
        content=str(item["content"]),
        tags=list(item.get("tags", [])),
        source=str(item.get("source", "host")),
    )


def _create_default_http_client():
    """
    创建默认 httpx.Client。

    学习说明：
    延迟导入 httpx，避免测试 fake adapter 时强依赖网络库初始化。
    """
    try:
        import httpx
    except ModuleNotFoundError as exc:
        raise HostKnowledgeError("missing dependency for host knowledge adapter: httpx") from exc
    return httpx.Client()