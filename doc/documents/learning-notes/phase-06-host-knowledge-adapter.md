# 阶段 6 学习记录：宿主站知识库 Adapter

- 版本：v0.1.0
- 开发日期：2026-05-26
- 关联任务：阶段 6 - 宿主站知识库 Adapter

## 本阶段目标

实现通过 HTTP 读取宿主站已发布知识库的 Adapter。第一目标宿主站是 SoloSales，约定调用 `/api/ai/knowledge/search`。

这一阶段的核心是把“宿主站数据”和“客服服务数据”分离开，让 Python 服务只关注统一检索接口，不直接依赖宿主站内部实现。

## 本次完成内容

- 新增 `src/customer_service/adapters/knowledge_host.py`。
- 新增 `src/customer_service/adapters/solosales.py`。
- 新增 `tests/test_host_knowledge_adapter.py`。
- 同步新增 `learning-code/customer_service/adapters/` 学习镜像。
- 支持 host 知识优先于 local 知识。
- 支持 host 超时时降级到 local 知识。
- 支持 token 错误时返回安全错误，不静默降级。

## 涉及文件

- [src/customer_service/adapters/knowledge_host.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/adapters/knowledge_host.py)
- [src/customer_service/adapters/solosales.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/adapters/solosales.py)
- [tests/test_host_knowledge_adapter.py](D:/coding/codex-project/Agents/CustomerService/tests/test_host_knowledge_adapter.py)
- [learning-code/customer_service/adapters/](D:/coding/codex-project/Agents/CustomerService/learning-code/customer_service/adapters)

## Python 知识点

### 1. Adapter 模式

Adapter 模式用于隔离外部系统差异。项目内部只关心统一接口：

```python
adapter.search(tenant_id="tenant-a", query="退货", limit=5)
```

至于 SoloSales 的 URL、请求头、响应结构，都封装在 `SoloSalesKnowledgeAdapter` 里。

### 2. 使用 Protocol 方便测试

`HttpClient` 是一个 `Protocol`，只要求对象有 `post(...)` 方法。

测试里可以传入 `FakeHttpClient`，不需要真实网络，也不需要启动 SoloSales。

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
      "content": "签收后7天内可以退货",
      "tags": ["售后"],
      "source": "solosales"
    }
  ]
}
```

## 安全边界

Python 服务不直接访问 SoloSales 数据库，也不信任浏览器直接传来的用户身份。

SoloSales 应负责：

- 校验当前用户登录态。
- 判断是否有权限访问订单和知识库。
- 只返回已发布、可给 AI 使用的知识内容。
- 使用服务 token 调用 Python 服务或接收 Python 服务调用。

Python 服务负责：

- 校验服务间认证。
- 对超时进行可控降级。
- 将 host/local 知识统一成内部结构。

## 降级策略

当前策略：

- host 成功：返回 host 结果，并将 local 结果排在后面。
- host 超时：返回 local 结果。
- host 401/403：抛出 `HostKnowledgeAuthError`，不降级。
- host 其他错误：抛出 `HostKnowledgeError`。

认证错误不降级，是为了避免服务 token 配错时被本地知识掩盖。

## 调试命令

```powershell
python -m pytest -q tests/test_host_knowledge_adapter.py
python -c "from src.customer_service.adapters.knowledge_host import HostKnowledgeTimeoutError; print(issubclass(HostKnowledgeTimeoutError, TimeoutError))"
```

## 常见错误

### 1. 401 或 403

检查：

- `service_token` 是否和 SoloSales 配置一致。
- 请求头是否为 `Authorization: Bearer <token>`。
- SoloSales 是否允许该 token 读取知识库。

### 2. host 超时

检查：

- `search_url` 是否正确。
- SoloSales 服务是否启动。
- 网络是否可达。
- `timeout_seconds` 是否过小。

### 3. host 结果为空但 local 有结果

检查 SoloSales 是否只返回已发布知识，以及 query 是否真的能命中宿主站知识库。

## 排查思路

遇到 host 检索问题，先区分错误类型：

1. 认证失败。
2. 超时。
3. 正常返回但结果为空。
4. 返回结构不符合契约。

## 验收结果

本阶段完成了宿主站知识库 Adapter 和降级策略，为后续双知识库检索链路打下了基础。
