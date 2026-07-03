# CustomerService v0.1.0 规格说明


## 关联文档
- [开发计划](../../plans/CustomerService-v0.1.0-plan.md)
- [任务清单](./v0.1.0-tasks.md)
- [项目介绍](../../documents/CustomerService-v0.1.0-introduction.md)
## 1. 项目目标

CustomerService 是一个可插拔、可独立部署的电商智能客服服务。它使用 Python、FastAPI、LangChain 构建，提供统一 Chat API、多模型接入、双知识库、模板化回复和低 token 规则回复能力。

该服务的首个宿主站适配目标是 SoloSales。SoloSales 是基于 Next.js、Prisma、Better Auth、Upstash Redis 的独立站电商系统，已包含商品、订单、知识库、客服会话等业务模型。CustomerService 与 SoloSales 的集成采用安全代理模式：SoloSales 继续负责用户鉴权、订单权限、业务数据查询和脱敏，Python 服务只负责基于受控上下文生成客服回复。

## 2. 边界和原则

### 服务负责

- 多模型 LangChain 调用。
- 客服意图处理和回复生成。
- 服务自身知识库管理和检索。
- 宿主站知识库只读读取。
- 模板化回复渲染。
- 低 token 通用回复命中。
- 敏感信息遮罩和输出安全检查。
- 可配置 adapter 和 Docker 化部署。

### 宿主站负责

- 用户登录态和权限校验。
- 订单、商品、售后、用户数据查询。
- 原始敏感数据脱敏。
- 宿主站知识库发布管理。
- 前端客服入口和会话展示。
- 与现有业务系统兼容的 fallback。

### 禁止行为

- Python 服务不得直连宿主站生产数据库。
- Python 服务不得持有 Better Auth 用户 session。
- Python 服务不得接收完整手机号、邮箱、地址、支付流水、API key、token、内部备注。
- LLM 不得承诺已退款、已取消订单、已改价、已发货等真实业务动作。

## 3. 总体架构

```text
商城前台 / 管理后台
        |
        v
宿主站 API 网关，例如 SoloSales /api/chat
        |
        | 鉴权、权限校验、数据脱敏、上下文组装
        v
CustomerService FastAPI 服务
        |
        | 模板引擎 / 规则回复 / 检索 / LangChain
        v
模型供应商：OpenAI、Gemini、DeepSeek、GLM、MiniMax
```

核心设计是服务化隔离。宿主站永远是业务数据边界，客服服务是可替换的 AI 网关。

## 4. Adapter 设计

### ModelAdapter

支持 provider：

- `openai`
- `gemini`
- `deepseek`
- `glm`
- `minimax`

OpenAI 和 Gemini 使用 LangChain 官方 provider。DeepSeek、GLM、MiniMax 使用 OpenAI-compatible adapter，通过 `base_url` 和模型名配置。

### StoreAdapter

- `mock`：本地演示数据。
- `http`：通用 HTTP 宿主站接口。
- `solosales`：SoloSales 默认字段契约和接口封装。

### KnowledgeAdapter

- `local`：服务自身知识库。
- `host_live`：实时读取宿主站知识库。
- `host_cached`：短缓存读取宿主站知识库。
- `host_sync`：定时同步宿主站已发布知识。

### AuthAdapter

- `bearer_token`：服务间固定 token。
- `hmac`：请求体签名校验。
- `jwt`：可选，后续用于平台化多租户。

### HandoffAdapter

- `response_only`：只在响应中返回 `requires_human=true`。
- `host_ticket_api`：调用宿主站工单 API。
- `webhook`：调用外部客服系统 webhook。

## 5. SoloSales 接入方案

SoloSales 侧保留 `/api/chat`。该接口继续对前端提供兼容响应：

```json
{
  "success": true,
  "data": {
    "sessionId": "chat_xxx",
    "response": {},
    "context": {}
  }
}
```

SoloSales `/api/chat` 的职责：

1. 使用 Better Auth 服务端 session 获取真实用户。
2. 不信任客户端传入的 `userId` 或 `userEmail`。
3. 识别 intent，按权限查询订单、商品、知识库。
4. 对上下文执行脱敏和字段 allowlist。
5. 调用 CustomerService。
6. 保存 `Conversation` 和 `ChatMessage`。
7. 服务不可用时返回本地 fallback，并提示转人工。

建议 SoloSales 新增只读知识库接口：

```http
POST /api/ai/knowledge/search
Authorization: Bearer <SERVICE_TOKEN>
```

该接口只返回 `KnowledgeBase.status = PUBLISHED` 的内容。

## 6. 双知识库方案

### 服务自身知识库

服务自身知识库用于通用 FAQ、售后政策、品牌话术、跨站点通用知识。

建议数据模型：

- `KnowledgeCategory`
- `KnowledgeArticle`
- `KnowledgeRevision`
- `KnowledgeSource`
- `KnowledgeEmbedding`

知识条目示例：

```json
{
  "id": "kb_local_001",
  "tenant": "solo-sales",
  "locale": "zh-CN",
  "title": "退货政策",
  "content": "支持符合条件的退货申请...",
  "category": "售后",
  "tags": ["退货", "退款"],
  "status": "published",
  "source": "local"
}
```

### 宿主站知识库

宿主站知识库用于站点真实业务知识，例如 SoloSales 后台维护的 FAQ、政策、商品说明。

读取模式：

- `live`：实时查宿主站，默认推荐。
- `cached`：短缓存，降低延迟。
- `sync`：定时同步，适合高并发。

默认优先级：

- `host_knowledge`: 100
- `local_published`: 70
- `synced_host_cache`: 60
- `mock`: 10

## 7. 回复模板系统

模板使用 mustache 风格字段：

```text
您的订单 {{order.id_masked}} 当前状态是 {{order.status_label}}。
```

模板模式：

- `exact_reply`：字段齐全时直接返回，不调用 LLM。
- `guided_reply`：模板生成主内容，LLM 可选短润色。
- `fallback_reply`：数据不足、服务异常或无命中时使用。

模板对象：

```json
{
  "id": "order_status_default",
  "tenant": "solo-sales",
  "intent": "order_status",
  "mode": "exact_reply",
  "locale": "zh-CN",
  "required_fields": ["order.id_masked", "order.status_label"],
  "template": "您的订单 {{order.id_masked}} 当前状态是 {{order.status_label}}。",
  "enabled": true
}
```

## 8. 建议通用回复模板

### 欢迎语

```text
您好，我是 {{shop.name}} 智能客服。您可以问我商品、订单、物流、退换货或优惠相关问题。
```

### 商品咨询

```text
{{product.name}} 当前{{product.stock_status}}，价格为 {{product.price_display}}。您可以在这里查看详情：{{product.url}}
```

### 商品缺货

```text
{{product.name}} 当前暂时缺货。建议您收藏商品页，库存恢复后再下单。
```

### 订单状态

```text
您的订单 {{order.id_masked}} 当前状态是 {{order.status_label}}，履约状态为 {{order.fulfillment_status}}。
```

### 物流查询

```text
订单 {{order.id_masked}} 的物流状态是 {{order.tracking_status}}。预计送达时间：{{order.estimated_delivery}}。
```

### 支付状态

```text
订单 {{order.id_masked}} 的支付状态是 {{order.paid_status}}。如页面显示异常，请刷新订单页后再确认。
```

### 退货政策

```text
关于{{policy.title}}：{{policy.summary}} 如订单已发货或已签收，建议先查看订单详情中的售后入口。
```

### 缺少订单号

```text
请提供订单号，或登录后从“我的订单”进入客服，我才能帮您查询订单状态。
```

### 未登录查询订单

```text
为保护订单隐私，请先登录账号后再查询订单信息。
```

### 查不到订单

```text
我没有找到可查询的订单记录。请确认订单号是否正确，或登录下单账号后重试。
```

### 转人工

```text
这个问题需要人工客服进一步确认。我已为您标记转人工，请补充问题详情，客服会继续处理。
```

### 无知识命中

```text
我暂时没有找到明确答案。您可以换一种问法，或让我帮您转人工客服。
```

## 9. 低 token 通用回复

以下回复由规则引擎直接返回，不进入 LLM：

- `greeting`：您好，我在。请问需要查询商品、订单、物流还是售后？
- `thanks`：不客气。如还有其他问题，可以继续告诉我。
- `goodbye`：好的，如后续需要帮助，随时联系。
- `ask_order_id`：请提供订单号，我再帮您查询。
- `ask_login_for_order`：为保护隐私，请先登录后查询订单。
- `ask_product_name`：请提供商品名称或商品链接。
- `ask_more_detail`：请补充更多信息，例如订单号、商品名或遇到的问题。
- `not_found`：暂时没有找到相关信息，建议换个问法或转人工。
- `cannot_modify_order`：我不能直接修改订单。如需改地址、取消或退款，请走订单详情页或联系人工客服。
- `cannot_promise_refund`：退款需按订单状态和售后政策审核，我不能直接承诺退款结果。
- `human_required`：该问题需要人工确认，我将为您转人工客服。
- `out_of_scope`：这个问题超出了店铺客服范围，我可以帮您处理商品、订单、物流和售后问题。
- `unsafe_request`：出于安全原因，我不能处理该请求。
- `rate_limited`：请求过于频繁，请稍后再试。
- `service_busy`：客服服务暂时繁忙，请稍后重试。
- `llm_fallback`：我现在无法生成完整回答，但可以先帮您转人工处理。
- `no_order_access`：未验证订单归属前，我不能展示订单信息。
- `policy_only`：我可以说明政策，但具体处理结果需要以订单页面或人工客服确认为准。
- `stock_uncertain`：库存变化较快，请以商品详情页和结算页显示为准。
- `payment_sensitive`：支付信息涉及隐私，请到订单详情页查看或联系人工客服。

## 10. 安全字段 allowlist

允许模板和 LLM 上下文使用：

- `shop.name`
- `shop.support_email_masked`
- `product.name`
- `product.price_display`
- `product.stock_status`
- `product.url`
- `order.id_masked`
- `order.status_label`
- `order.created_date`
- `order.paid_status`
- `order.fulfillment_status`
- `order.tracking_status`
- `order.estimated_delivery`
- `policy.title`
- `policy.summary`
- `handoff.channel_label`

禁止字段：

- 完整邮箱
- 完整手机号
- 收货地址
- 支付流水
- 银行卡
- 完整 tracking token
- API key
- 管理员备注
- 内部成本价

## 11. API 契约

### Chat API

```http
POST /v1/chat
Authorization: Bearer <SERVICE_TOKEN>
```

请求：

```json
{
  "tenant": "solo-sales",
  "session_id": "chat_xxx",
  "user": {
    "id": "u_xxx",
    "is_authenticated": true,
    "locale": "zh-CN"
  },
  "message": "我的订单什么时候发货？",
  "context": {
    "products": [],
    "orders": [
      {
        "id_masked": "******A12345",
        "status_label": "已发货",
        "tracking_status": "运输中"
      }
    ],
    "knowledge": []
  }
}
```

响应：

```json
{
  "answer": "您的订单 ******A12345 当前状态是已发货。",
  "intent": "order_status",
  "confidence": 0.86,
  "answer_mode": "template",
  "llm_used": false,
  "sources": ["order:******A12345"],
  "requires_human": false,
  "provider": "template"
}
```

### 模板管理 API

```http
GET /v1/admin/templates
POST /v1/admin/templates
PUT /v1/admin/templates/{id}
POST /v1/admin/templates/{id}/publish
```

### 知识库管理 API

```http
GET /v1/admin/knowledge/articles
POST /v1/admin/knowledge/articles
PUT /v1/admin/knowledge/articles/{id}
POST /v1/admin/knowledge/articles/{id}/publish
POST /v1/admin/knowledge/articles/{id}/archive
POST /v1/admin/knowledge/reindex
```

## 12. 配置示例

```yaml
service:
  tenant: solo-sales
  public_mode: false
  log_redaction: true

llm:
  provider: deepseek
  model: deepseek-chat
  api_key_env: DEEPSEEK_API_KEY
  base_url: https://api.deepseek.com
  timeout_seconds: 30
  max_retries: 2

security:
  service_token_env: CUSTOMER_AI_SERVICE_TOKEN
  require_hmac: true
  allowed_origins:
    - https://your-domain.com

knowledge:
  local_enabled: true
  host_enabled: true
  host_mode: live
  host_cache_ttl_seconds: 300
  max_context_items: 6
  max_context_chars: 6000

adapters:
  store: http
  retriever: host_knowledge_api
  handoff: response_only

templates:
  enabled: true
  default_mode: exact_reply
  allow_guided_reply: false
```

## 13. 测试和验收标准

- 配置缺失时服务启动失败并给出清晰错误。
- 多模型 provider 可通过 fake LLM 和配置测试覆盖。
- 模板字段 allowlist 和 denylist 校验通过。
- 问候、感谢、缺少订单号、未登录查订单不调用 LLM。
- 商品、订单、物流字段齐全时使用模板直接返回。
- 未发布知识不会被检索。
- 宿主站知识库 token 错误时拒绝读取。
- Python 服务不可用时 SoloSales fallback 生效。
- `pytest`、`ruff check .`、Docker 冒烟测试通过。
## 14. 运行版代码、学习镜像和学习文档职责边界

CustomerService 采用三层交付规范，目的是同时满足真实运行和学习分析两个目标。

### 14.1 运行版代码

- 目录：`src/customer_service/`。
- 职责：真实运行、测试、打包、部署。
- 注释风格：简洁中文文件头、必要 docstring、关键设计注释。
- 限制：不得写大段教学分析；不得依赖 `learning-code/`。

### 14.2 学习镜像代码

- 目录：`learning-code/customer_service/`。
- 职责：作为 `src/` 的学习镜像，用详细中文注释解释每个模块、类、函数和关键逻辑。
- 注释风格：面向学习，解释功能、参数、返回值、异常、设计原因、调试建议。
- 限制：不得作为生产运行入口；不得被 Docker、pytest、部署脚本引用。

### 14.3 学习文档

- 目录：`[learning-notes/README.md](../../documents/learning-notes/README.md)`。
- 职责：记录每个阶段的 Python、FastAPI、LangChain 学习内容和调试过程。
- 内容：项目结构分析、调用链路、配置排查、模型初始化、prompt 调试、token 消耗分析、RAG 检索排查、常见错误和解决方案。

## 15. 中文注释与学习记录标准

### 15.1 运行版文件头标准

每个 `src/` 代码文件必须以中文文件头开头，包含：

- 开发日期。
- 版本号。
- 关联任务。
- 功能变化列表。

### 15.2 学习镜像注释标准

每个 `learning-code/` 中的函数必须说明：

- 函数用途。
- 学习说明。
- 参数含义。
- 返回值。
- 可能异常。
- 设计原因。
- 调试建议。

### 15.3 调试记录标准

每个阶段的学习记录必须至少包含：

- 本阶段目标。
- Python 知识点。
- FastAPI 或 LangChain 知识点。
- 本阶段关键调试命令。
- 可能出现的错误。
- 如何从日志定位问题。
- 本阶段测试说明。

