# 阶段 6 学习记录：宿主站知识库 Adapter

版本：v0.1.0  
开发日期：2026-05-26  
关联任务：阶段 6 - 宿主站知识库 Adapter

## 本阶段目标

本阶段实现通过 HTTP 读取宿主站已发布知识库的 Adapter。第一目标宿主站是 SoloSales，调用契约为 `/api/ai/knowledge/search`。

完成内容：

- 新增 `src/customer_service/adapters/knowledge_host.py`。
- 新增 `src/customer_service/adapters/solosales.py`。
- 新增 `tests/test_host_knowledge_adapter.py`。
- 同步新增 `learning-code/customer_service/adapters/` 学习镜像。
- 支持 host 知识优先于 local 知识。
- 支持 host 超时时降级到 local 知识。
- 支持 token 错误时返回安全错误，不静默降级。

## Python 知识点

### 1. Adapter 模式

Adapter 模式用于隔离外部系统差异。本项目内部只关心统一接口：

```python
adapter.search(tenant_id="tenant-a", query="退货", limit=5)
```

至于 SoloSales 的 HTTP URL、请求头、响应结构，都封装在 `SoloSalesKnowledgeAdapter` 中。

### 2. 使用 Protocol 方便测试

`HttpClient` 是一个 `Protocol`，只要求对象有 `post(...)` 方法。

测试中可以传入 `FakeHttpClient`，不需要真实网络，也不需要启动 SoloSales。

### 3. 异常分层

本阶段定义了：

- `HostKnowledgeError`：基础错误。
- `HostKnowledgeAuthError`：token 或权限错误。
- `HostKnowledgeTimeoutError`：超时错误。

这样上层可以根据错误类型做不同处理。

## SoloSales 契约

请求：

```http
POST /api/ai/knowledge/search
Authorization: Bearer <service-token>
Content-Type: application/json
```

请求体：

```json
{
  "tenant_id": "tenant-a",
  "query": "退货",
  "limit": 5
}
```

响应体：

```json
{
  "success": true,
  "data": [
    {
      "id": "host-1",
      "title": "退货政策",
      "content": "签收后 7 天内可以退货。",
      "tags": ["售后"],
      "source": "solosales"
    }
  ]
}
```

## 安全边界

Python 服务不直接访问 SoloSales 数据库，也不信任浏览器传来的用户身份。

SoloSales 应负责：

- 校验当前用户登录态。
- 判断用户是否有权限访问订单、商品和知识库。
- 只返回已发布、允许 AI 使用的知识内容。
- 使用服务间 token 调用 Python 服务或接受 Python 服务调用。

Python 服务负责：

- 校验宿主站返回状态。
- 对 token 错误明确失败。
- 对超时进行可控降级。
- 将 host/local 知识统一成内部可用结构。

## 降级策略

当前策略：

- host 成功：返回 host 结果，并把 local 结果排在后面。
- host 超时：返回 local 结果。
- host 401/403：抛出 `HostKnowledgeAuthError`，不降级。
- host 其他错误：抛出 `HostKnowledgeError`。

认证错误不降级，是为了避免服务 token 配错时被本地知识掩盖。

## 调试命令

### 运行阶段 6 测试

```bash
python -m pytest -q tests/test_host_knowledge_adapter.py
```

### 验证超时错误类型

```bash
python -c "from src.customer_service.adapters.knowledge_host import HostKnowledgeTimeoutError; print(issubclass(HostKnowledgeTimeoutError, TimeoutError))"
```

## 常见错误与排查

### 1. 401 或 403

优先检查：

- `service_token` 是否和 SoloSales 配置一致。
- 请求头是否为 `Authorization: Bearer <token>`。
- SoloSales 的接口是否允许该服务 token 读取知识库。

### 2. host 超时

检查：

- `search_url` 是否正确。
- SoloSales 服务是否启动。
- 网络是否可达。
- `timeout_seconds` 是否设置过小。

### 3. host 结果为空但 local 有结果

检查 SoloSales 是否只返回已发布知识，以及 query 是否能命中宿主站知识库。

## 日志样例

```text
INFO host_knowledge search tenant=tenant-a query="退货" source=solosales results=1
WARN host_knowledge timeout tenant=tenant-a fallback=local
ERROR host_knowledge unauthorized tenant=tenant-a
```