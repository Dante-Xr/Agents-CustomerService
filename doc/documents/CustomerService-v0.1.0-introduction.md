# CustomerService v0.1.0 项目介绍

## 项目概述

CustomerService 是一个面向电商独立站的可插拔智能客服 Agent 项目。它以 Python、FastAPI、LangChain 为核心，目标是打包成一个独立服务，让不同宿主站只需要配置服务地址、鉴权参数、知识库接口、字段映射和模型参数，即可获得智能客服能力。

项目首个适配目标是 SoloSales 独立站项目：

```text
https://github.com/Dante-Xr/solo-sales
```

SoloSales 已具备 Next.js、Prisma、Better Auth、Upstash Redis、商品、订单、知识库、客服会话等基础能力。CustomerService 不替代 SoloSales 的业务系统，而是作为安全隔离的 AI 推理与客服回复服务接入。

## 为什么做成独立服务

如果把 AI 客服直接写进独立站代码，会带来几个问题：

- 模型厂商切换困难。
- 客服逻辑和电商业务耦合过深。
- 多项目复用成本高。
- LLM API key 和用户敏感数据容易混在一个系统里。
- 不同宿主站的知识库和订单系统难以统一接入。

CustomerService 的定位是“可插拔客服 AI Gateway”。宿主站继续控制用户身份、订单权限和业务数据；CustomerService 只接收经过脱敏和授权的最小上下文，然后生成回复。

## 核心能力

### 1. 多模型接入

CustomerService 计划支持：

- OpenAI
- Gemini
- DeepSeek
- GLM
- MiniMax

OpenAI 和 Gemini 使用 LangChain 官方 provider。DeepSeek、GLM、MiniMax 通过 OpenAI-compatible 方式接入。模型切换通过 `.env` 或 `config.yaml` 完成，不需要修改业务代码。

### 2. 可插拔宿主站适配

项目提供 adapter 机制：

- `mock`：本地演示数据。
- `http`：通用 HTTP 宿主站接口。
- `solosales`：SoloSales 适配契约。

宿主站可通过代理接口调用 CustomerService。推荐接入方式是：前端请求宿主站 `/api/chat`，宿主站完成鉴权、查询和脱敏，再调用 CustomerService `/v1/chat`。

### 3. 数据安全边界

CustomerService v0.1.0 的安全原则是：业务数据属于宿主站。

因此：

- Python 服务不直连 SoloSales 数据库。
- Python 服务不持有 Better Auth session。
- Python 服务不直接查询订单归属。
- 客户端传入的 `userId` 和 `userEmail` 不可信。
- 订单查询必须由宿主站按登录用户校验后提供脱敏上下文。
- LLM 只接收安全字段。

禁止发送给 LLM 的数据包括：完整邮箱、手机号、地址、支付流水、银行卡、完整物流 token、API key、管理员备注、内部成本价。

### 4. 双知识库

CustomerService 支持两类知识库。

第一类是服务自身知识库，用于管理通用 FAQ、售后政策、品牌说明、客服话术等。它支持分类、文章、发布、归档、版本历史和检索。

第二类是宿主站知识库，用于读取 SoloSales 或其他独立站已有的已发布知识库内容。宿主站知识库通过只读 HTTP 接口提供，不暴露草稿、历史版本、创建人、管理员信息或内部备注。

默认优先级：

1. 宿主站已发布知识库。
2. CustomerService 自身已发布知识库。
3. 同步缓存的宿主站知识。
4. mock 演示知识。

### 5. 模板化回复

为了减少 token 消耗并提高回复一致性，CustomerService 支持参数化回复模板。例如：

```text
您的订单 {{order.id_masked}} 当前状态是 {{order.status_label}}。
```

模板可以使用宿主站提供的安全字段，例如商品名称、商品价格展示、库存状态、脱敏订单号、订单状态、物流状态、政策摘要等。

模板分为三类：

- `exact_reply`：字段齐全时直接返回，不调用 LLM。
- `guided_reply`：模板生成主要内容，LLM 可选做短句润色。
- `fallback_reply`：无足够数据或服务异常时返回。

### 6. 低 token 通用回复

CustomerService 会优先用规则引擎处理高频简单问题，避免不必要的 LLM 调用。

以下场景不调用 LLM：

- 问候。
- 感谢。
- 结束对话。
- 缺少订单号。
- 未登录查询订单。
- 缺少商品名。
- 不能修改订单。
- 不能承诺退款。
- 请求超出客服范围。
- 服务繁忙或触发限流。

这可以显著降低运行成本，并减少 LLM 产生不确定回答的风险。

## SoloSales 接入方式

SoloSales 推荐保留现有 `/api/chat` 作为前端入口。

请求路径：

```text
用户浏览器 -> SoloSales /api/chat -> CustomerService /v1/chat -> LLM Provider
```

SoloSales `/api/chat` 负责：

- 读取 Better Auth session。
- 校验用户身份。
- 查询当前用户可访问的订单。
- 查询已发布商品和知识库。
- 脱敏上下文。
- 调用 CustomerService。
- 保存会话和消息。
- CustomerService 不可用时返回 fallback。

CustomerService 负责：

- 意图识别。
- 规则回复。
- 模板回复。
- 本地知识库检索。
- 宿主站知识库检索。
- LangChain 多模型调用。
- 安全回答生成。

## 主要 API

### 聊天接口

```http
POST /v1/chat
Authorization: Bearer <SERVICE_TOKEN>
```

示例响应：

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

### 知识库管理接口

- `GET /v1/admin/knowledge/articles`
- `POST /v1/admin/knowledge/articles`
- `PUT /v1/admin/knowledge/articles/{id}`
- `POST /v1/admin/knowledge/articles/{id}/publish`
- `POST /v1/admin/knowledge/articles/{id}/archive`
- `POST /v1/admin/knowledge/reindex`

### 模板管理接口

- `GET /v1/admin/templates`
- `POST /v1/admin/templates`
- `PUT /v1/admin/templates/{id}`
- `POST /v1/admin/templates/{id}/publish`

## 配置示例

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

## v0.1.0 交付目标

v0.1.0 的目标不是一次性完成完整商业客服平台，而是先建立安全、可配置、可测试、可扩展的基础。

交付目标：

- 独立 FastAPI 服务可运行。
- 支持配置驱动的多模型接入。
- 支持 mock 数据运行演示。
- 支持服务自身知识库管理。
- 支持读取宿主站知识库。
- 支持模板化回复。
- 支持低 token 通用规则回复。
- 支持安全脱敏和字段 allowlist。
- 支持 SoloSales 接入契约。
- 支持 Docker 打包。
- 提供测试覆盖和验收清单。

## 相关文档

- `doc/specs/customer-service-agent/v0.1.0-checklist.md`
- `doc/specs/customer-service-agent/v0.1.0-spec.md`
- `doc/specs/customer-service-agent/v0.1.0-tasks.md`
- `doc/plans/CustomerService-v0.1.0-plan.md`
- `doc/documents/CustomerService-v0.1.0-introduction.md`
