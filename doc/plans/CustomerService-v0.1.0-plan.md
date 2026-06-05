# CustomerService v0.1.0 开发计划

> **面向执行代理的要求：** 实施本计划时，应使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，并按任务逐项执行。所有步骤使用 checkbox 追踪。

**目标：** 构建一个可插拔的 Python LangChain 电商智能客服服务，使其能够作为独立服务运行，并通过配置接入 SoloSales 或其他电商宿主站。

**架构：** CustomerService 是独立 FastAPI 服务。宿主站负责鉴权、授权、业务数据和脱敏；CustomerService 负责模型路由、知识检索、模板回复、低 token 规则回复和安全回答生成。SoloSales 是第一个官方宿主站集成目标。

**技术栈：** Python、FastAPI、LangChain、Pydantic Settings、可选 SQL/SQLite/Postgres 存储、可选向量索引、Docker、pytest、ruff、HTTP adapters、OpenAI-compatible 模型路由。

---


## 关联文档
- [项目介绍](../documents/CustomerService-v0.1.0-introduction.md)
- [规格说明](../specs/customer-service-agent/v0.1.0-spec.md)
- [任务清单](../specs/customer-service-agent/v0.1.0-tasks.md)
- [代码注释标准](../documents/CustomerService-v0.1.0-code-comment-standard.md)
- [验收说明](../documents/CustomerService-v0.1.0-release-acceptance.md)

## 当前状态

v0.1.0 是 CustomerService 的基础版本计划，后续的 v0.2.0 和 v0.2.2 都是在这个版本之上继续扩展并加固。当前仓库已经形成了独立服务、双代码规范、学习记录和阶段化文档结构，因此这份计划更适合作为基础规格和历史执行路径参考。

## 下一步

如果按这份计划继续阅读，建议直接跳到 [v0.1.0 规格说明](../specs/customer-service-agent/v0.1.0-spec.md) 和 [v0.1.0 任务清单](../specs/customer-service-agent/v0.1.0-tasks.md)，再结合 [项目介绍](../documents/CustomerService-v0.1.0-introduction.md) 理解基础边界。
## 1. 范围

v0.1.0 覆盖以下需求：

- Python LangChain 电商智能客服服务。
- FastAPI 后端和可选 Web/widget 接入。
- 为 OpenAI、Gemini、DeepSeek、GLM、MiniMax 做模型接入准备。
- 作为独立服务打包，实现即插即用部署。
- 通过配置接入宿主站。
- 以 SoloSales 作为首个宿主站适配目标。
- 强化数据安全边界。
- 兼容 SoloSales 现有 `/api/chat`、`KnowledgeBase`、`Conversation`、`ChatMessage` 概念。
- 支持服务自身知识库管理。
- 支持读取宿主站知识库。
- 支持可参数化回复模板。
- 支持低 token 通用回复，避免不必要的 LLM 调用。
- 支持 Docker 打包和可测试验收标准。

v0.1.0 不包含：

- Python 服务直连 SoloSales 生产数据库。
- 完整的知识库和模板管理后台 UI。
- 动态加载不受信任的第三方插件代码。
- Shopify、WooCommerce 的生产级实现；只预留 adapter 接口。

## 2. 仓库和文档布局

开发根目录：

```text
D:\coding\codex-project\Agents\CustomerService
```

文档布局：

```text
doc/
├── documents/
│   └── CustomerService-v0.1.0-introduction.md
├── plans/
│   └── CustomerService-v0.1.0-plan.md
└── specs/
    └── customer-service-agent/
        ├── v0.1.0-checklist.md
        ├── v0.1.0-spec.md
        └── v0.1.0-tasks.md
```

建议实现布局：

```text
app/
├── main.py
├── api/
├── adapters/
├── core/
├── knowledge/
├── llm/
├── rules/
├── schemas/
├── security/
├── service/
└── templates/
tests/
Dockerfile
.env.example
config.yaml.example
pyproject.toml
- [README.md](../../README.md)
```

## 3. 安全架构

- [ ] 将宿主站视为用户身份和业务数据的唯一可信来源。
- [ ] 不信任客户端提交的 `userId`、`userEmail`、订单归属、支付状态或退款状态。
- [ ] 订单上下文发送给 CustomerService 前，必须在宿主站完成鉴权和授权。
- [ ] 只向 CustomerService 和 LLM provider 发送 allowlist 中的脱敏字段。
- [ ] 阻止完整邮箱、手机号、地址、支付流水、token、API key、内部备注和成本字段进入模板、日志、LLM 上下文。
- [ ] 模板发布时校验字段 allowlist，模板渲染时再次校验。
- [ ] 实现服务间 bearer token 鉴权。
- [ ] 实现可选 HMAC 请求签名。
- [ ] 只记录脱敏后的请求和响应摘要。
- [ ] 本地知识、模板、宿主站知识缓存、聊天上下文必须按 tenant 隔离。

允许进入模板和 LLM 上下文的安全字段：

```text
shop.name
shop.support_email_masked
product.name
product.price_display
product.stock_status
product.url
order.id_masked
order.status_label
order.created_date
order.paid_status
order.fulfillment_status
order.tracking_status
order.estimated_delivery
policy.title
policy.summary
handoff.channel_label
```

## 4. 模型 Adapter 计划

- [ ] 实现 `ModelAdapter` 接口。
- [ ] OpenAI 使用 LangChain 官方 OpenAI chat model 集成。
- [ ] Gemini 使用 LangChain 官方 Google GenAI chat model 集成。
- [ ] DeepSeek 使用 OpenAI-compatible 配置。
- [ ] GLM 使用 OpenAI-compatible 配置。
- [ ] MiniMax 使用 OpenAI-compatible 配置。
- [ ] 通过 `.env` 和 `config.yaml` 选择 provider。
- [ ] 支持 model、API key env、base URL、timeout、retry、temperature、max tokens。
- [ ] 为测试提供 fake LLM 实现。

配置示例：

```yaml
llm:
  provider: deepseek
  model: deepseek-chat
  api_key_env: DEEPSEEK_API_KEY
  base_url: https://api.deepseek.com
  timeout_seconds: 30
  max_retries: 2
  temperature: 0.2
  max_tokens: 800
```

## 5. 宿主站集成计划

- [ ] 实现通用 HTTP 宿主站 adapter。
- [ ] 实现 SoloSales adapter 作为首个具体宿主站 profile。
- [ ] 保留宿主站 `/api/chat` 作为用户侧入口。
- [ ] 宿主站组装安全上下文并调用 CustomerService `/v1/chat`。
- [ ] 宿主站保存会话历史到自己的数据库。
- [ ] CustomerService 只返回答案和元数据，不执行真实业务变更。
- [ ] 宿主站处理 CustomerService 不可用时的 fallback。

SoloSales 侧建议新增或调整：

```text
src/app/api/chat/route.ts
src/app/api/ai/knowledge/search/route.ts
src/server/services/chat-context-service.ts
src/server/services/ai-customer-client.ts
src/server/services/chat-redaction-service.ts
src/server/config/ai-customer.ts
```

SoloSales 环境变量：

```text
AI_CUSTOMER_SERVICE_URL=http://localhost:8001
AI_CUSTOMER_SERVICE_TOKEN=change-me
AI_CUSTOMER_SERVICE_HMAC_SECRET=change-me
CHAT_ALLOWED_ORIGINS=http://localhost:3000,https://your-domain.com
CHAT_FALLBACK_ENABLED=true
```

## 6. 知识库计划

### 6.1 服务自身知识库

- [ ] 增加本地知识分类管理。
- [ ] 增加本地知识文章创建、更新、发布、归档。
- [ ] 增加版本历史。
- [ ] 每条文章增加 tenant 和 locale 字段。
- [ ] v0.1.0 增加关键词检索。
- [ ] 预留向量索引结构，便于后续 RAG 增强。
- [ ] 确保只有已发布本地知识能被聊天检索。

建议实体：

```text
KnowledgeCategory
KnowledgeArticle
KnowledgeRevision
KnowledgeSource
KnowledgeEmbedding
```

### 6.2 宿主站知识读取

- [ ] 增加 `HostKnowledgeAdapter`。
- [ ] 支持实时搜索宿主站知识库。
- [ ] 支持短缓存模式。
- [ ] 预留定时同步模式。
- [ ] 对 SoloSales，只读取已发布 `KnowledgeBase` 条目。
- [ ] 不读取宿主站草稿、历史、管理元数据或内部备注。

推荐宿主站契约：

```http
POST /api/ai/knowledge/search
Authorization: Bearer <SERVICE_TOKEN>
```

```json
{
  "query": "退货政策",
  "locale": "zh-CN",
  "tenant": "solo-sales",
  "limit": 5
}
```

## 7. 模板回复计划

- [ ] 实现 mustache 风格模板渲染器。
- [ ] 支持 `exact_reply`、`guided_reply`、`fallback_reply`。
- [ ] 按 tenant、intent、locale、mode 匹配模板。
- [ ] 渲染前校验必需字段。
- [ ] 必需字段缺失时返回追问模板。
- [ ] 增加模板管理 API。
- [ ] 增加响应元数据：`answer_mode`、`llm_used`、`template_id`。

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

推荐模板：

- 欢迎语：`您好，我是 {{shop.name}} 智能客服。您可以问我商品、订单、物流、退换货或优惠相关问题。`
- 商品咨询：`{{product.name}} 当前{{product.stock_status}}，价格为 {{product.price_display}}。您可以在这里查看详情：{{product.url}}`
- 商品缺货：`{{product.name}} 当前暂时缺货。建议您收藏商品页，库存恢复后再下单。`
- 订单状态：`您的订单 {{order.id_masked}} 当前状态是 {{order.status_label}}，履约状态为 {{order.fulfillment_status}}。`
- 物流状态：`订单 {{order.id_masked}} 的物流状态是 {{order.tracking_status}}。预计送达时间：{{order.estimated_delivery}}。`
- 支付状态：`订单 {{order.id_masked}} 的支付状态是 {{order.paid_status}}。如页面显示异常，请刷新订单页后再确认。`
- 退货政策：`关于{{policy.title}}：{{policy.summary}} 如订单已发货或已签收，建议先查看订单详情中的售后入口。`
- 缺少订单号：`请提供订单号，或登录后从“我的订单”进入客服，我才能帮您查询订单状态。`
- 需要登录：`为保护订单隐私，请先登录账号后再查询订单信息。`
- 查不到订单：`我没有找到可查询的订单记录。请确认订单号是否正确，或登录下单账号后重试。`
- 转人工：`这个问题需要人工客服进一步确认。我已为您标记转人工，请补充问题详情，客服会继续处理。`
- 无知识命中：`我暂时没有找到明确答案。您可以换一种问法，或让我帮您转人工客服。`

## 8. 低 token 规则计划

- [ ] 在检索和 LLM 调用前实现 intent/rule router。
- [ ] 对高频简单问题直接返回通用回复。
- [ ] 字段存在时使用模板回答结构化事实。
- [ ] 只有模糊、多来源、上下文复杂或需要自然语言综合的问题才调用 LLM。

必须不调用 LLM 的直接回复：

```text
greeting: 您好，我在。请问需要查询商品、订单、物流还是售后？
thanks: 不客气。如还有其他问题，可以继续告诉我。
goodbye: 好的，如后续需要帮助，随时联系。
ask_order_id: 请提供订单号，我再帮您查询。
ask_login_for_order: 为保护隐私，请先登录后查询订单。
ask_product_name: 请提供商品名称或商品链接。
ask_more_detail: 请补充更多信息，例如订单号、商品名或遇到的问题。
not_found: 暂时没有找到相关信息，建议换个问法或转人工。
cannot_modify_order: 我不能直接修改订单。如需改地址、取消或退款，请走订单详情页或联系人工客服。
cannot_promise_refund: 退款需按订单状态和售后政策审核，我不能直接承诺退款结果。
human_required: 该问题需要人工确认，我将为您转人工客服。
out_of_scope: 这个问题超出了店铺客服范围，我可以帮您处理商品、订单、物流和售后问题。
unsafe_request: 出于安全原因，我不能处理该请求。
rate_limited: 请求过于频繁，请稍后再试。
service_busy: 客服服务暂时繁忙，请稍后重试。
llm_fallback: 我现在无法生成完整回答，但可以先帮您转人工处理。
no_order_access: 未验证订单归属前，我不能展示订单信息。
policy_only: 我可以说明政策，但具体处理结果需要以订单页面或人工客服确认为准。
stock_uncertain: 库存变化较快，请以商品详情页和结算页显示为准。
payment_sensitive: 支付信息涉及隐私，请到订单详情页查看或联系人工客服。
```

Token 控制默认值：

- [ ] `exact_reply` 模板消耗 0 LLM token。
- [ ] 通用规则回复消耗 0 LLM token。
- [ ] 最多发送最近 4 轮对话给 LLM。
- [ ] 最多发送 6 个上下文条目。
- [ ] 每条知识片段最多 500 字符。
- [ ] 高频回答结果启用缓存。

## 9. API 计划

### 主聊天 API

```http
POST /v1/chat
Authorization: Bearer <SERVICE_TOKEN>
```

响应字段：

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

### 管理 API

- [ ] `GET /v1/admin/templates`
- [ ] `POST /v1/admin/templates`
- [ ] `PUT /v1/admin/templates/{id}`
- [ ] `POST /v1/admin/templates/{id}/publish`
- [ ] `GET /v1/admin/knowledge/articles`
- [ ] `POST /v1/admin/knowledge/articles`
- [ ] `PUT /v1/admin/knowledge/articles/{id}`
- [ ] `POST /v1/admin/knowledge/articles/{id}/publish`
- [ ] `POST /v1/admin/knowledge/articles/{id}/archive`
- [ ] `POST /v1/admin/knowledge/reindex`

## 10. 实施任务

### 任务 1：项目脚手架

- [ ] 创建 Python 项目结构。
- [ ] 增加 FastAPI app 和 `/health` endpoint。
- [ ] 增加 pytest 和 ruff 配置。
- [ ] 增加 `.env.example` 和 `config.yaml.example`。
- [ ] 验证 `uvicorn app.main:app --port 8001` 可启动。

### 任务 2：配置系统

- [ ] 实现 Pydantic settings。
- [ ] 加载 `.env` 和 `config.yaml`。
- [ ] 校验服务 token、LLM provider、模型设置和安全设置。
- [ ] 增加有效配置和无效配置测试。

### 任务 3：LLM 模型工厂

- [ ] 实现模型工厂和 provider enum。
- [ ] 增加 OpenAI/Gemini 官方 provider。
- [ ] 增加 DeepSeek/GLM/MiniMax 的 OpenAI-compatible provider。
- [ ] 增加测试用 fake LLM。

### 任务 4：安全与脱敏

- [ ] 实现 bearer token middleware。
- [ ] 实现可选 HMAC 校验。
- [ ] 实现 redaction utilities。
- [ ] 实现字段 allowlist 和 denylist 检查。
- [ ] 增加 PII 和禁止字段测试。

### 任务 5：本地知识库

- [ ] 实现本地知识模型和 repository。
- [ ] 增加知识库管理 API。
- [ ] 增加发布和归档流程。
- [ ] 增加关键词检索。
- [ ] 增加 tenant 和 locale 过滤测试。

### 任务 6：宿主站知识库 Adapter

- [ ] 实现通用宿主站知识搜索 client。
- [ ] 实现 SoloSales profile。
- [ ] 增加 timeout、retry 和 fallback 行为。
- [ ] 增加宿主站成功、鉴权失败、超时、本地 fallback 测试。

### 任务 7：模板系统

- [ ] 实现模板模型。
- [ ] 实现模板渲染器。
- [ ] 实现发布校验。
- [ ] 实现模板管理 API。
- [ ] 增加 exact、guided、fallback、缺字段、locale、tenant 测试。

### 任务 8：低 token 规则引擎

- [ ] 实现 intent/rule 匹配。
- [ ] 增加通用回复。
- [ ] 确保命中规则时跳过 LLM。
- [ ] 增加断言 fake LLM 未被调用的测试。

### 任务 9：客服 Agent 流程

- [ ] 实现编排流程：rule -> template -> retrieval -> LLM -> fallback。
- [ ] 返回稳定响应 schema。
- [ ] 增加防编造 guardrails。
- [ ] 增加订单、商品、政策、缺数据、未知问题测试。

### 任务 10：SoloSales 集成契约

- [ ] 文档化 SoloSales 环境变量。
- [ ] 定义 `/api/ai/knowledge/search` 契约。
- [ ] 定义 `/api/chat` 代理的安全上下文 schema。
- [ ] 定义 fallback 行为。
- [ ] 增加契约测试或 fixture 示例。

### 任务 11：Docker 和运行时

- [ ] 增加 Dockerfile。
- [ ] 增加 docker-compose example。
- [ ] 增加运行说明。
- [ ] 验证容器健康检查 endpoint。

### 任务 12：最终验收

- [ ] 运行 `pytest`。
- [ ] 运行 `ruff check .`。
- [ ] 运行 FastAPI 本地冒烟测试。
- [ ] 运行 Docker build/run 冒烟测试。
- [ ] 复读 checklist，确认 v0.1.0 无遗漏需求。

## 11. 验收标准

- [ ] 服务可以在没有 SoloSales 的情况下通过配置启动。
- [ ] 服务可以回答 mock 电商客服问题。
- [ ] 服务可以通过配置切换模型 provider。
- [ ] 服务可以管理自身已发布知识库。
- [ ] 服务可以通过 HTTP adapter 读取宿主站知识库。
- [ ] 精确模板和通用回复不会调用 LLM。
- [ ] 敏感数据不会进入模板、日志和 LLM 上下文。
- [ ] SoloSales 可以通过代理方式接入，且不改变公开聊天响应结构。
- [ ] Docker 打包可运行。
- [ ] 测试覆盖配置、安全、模板、规则、知识库、adapter 和 Chat API。
## 12. 双代码交付规范

本项目从 v0.1.0 开始采用“运行版代码 + 学习镜像代码 + 学习文档”的三层交付方式。

### 12.1 目录职责

```text
src/
└── customer_service/          # 运行版源码，唯一用于测试、打包、部署的代码
learning-code/
└── customer_service/          # 学习镜像代码，与 src 同结构、同行为，但包含详细中文解释注释
- [learning-notes/README.md](../documents/learning-notes/README.md)  # 学习记录，沉淀 Python、FastAPI、LangChain 调试和分析过程
tests/                         # 只测试 src，不测试 learning-code
```

### 12.2 运行版源码规则

- [ ] `src/` 是唯一生产代码来源。
- [ ] 每个运行版代码文件顶部必须使用中文文件头，记录开发日期、版本号、关联任务和本次功能变化。
- [ ] 运行版源码只写必要 docstring 和关键设计注释，不写大段教学解释。
- [ ] Docker、pytest、ruff、运行入口都只引用 `src/`。

运行版文件头模板：

```python
"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：任务 3 - LLM 模型工厂
功能变化：
1. 新增统一模型创建入口。
2. 支持 OpenAI、Gemini、DeepSeek、GLM、MiniMax 的 provider 配置。
3. 为测试预留 fake LLM。
"""
```

### 12.3 学习镜像代码规则

- [ ] `learning-code/` 与 `src/` 保持同路径、同函数、同行为。
- [ ] 学习镜像用于学习分析，不参与生产构建、部署和自动化测试。
- [ ] 每个模块、类、函数都必须写详细中文解释，说明功能、参数、返回值、异常、设计原因和调试入口。
- [ ] 学习镜像可以比运行版包含更多注释，但不得改变业务逻辑。

学习镜像函数注释模板：

```python
def create_chat_model(config: LLMConfig) -> BaseChatModel:
    """
    根据配置创建 LangChain 聊天模型实例。

    学习说明：
    这个函数体现了“工厂模式”：业务代码不直接关心具体模型供应商，
    只把配置交给统一入口，由这里决定创建哪一种 ChatModel。

    参数：
        config: LLM 配置，包含 provider、model、api_key、base_url 等。

    返回：
        LangChain ChatModel 实例。

    调试建议：
        如果模型初始化失败，优先检查 provider、base_url、API key 和模型名。
    """
```

### 12.4 学习文档规则

- [ ] 每个开发阶段必须补充学习记录。
- [ ] 学习记录放在 [learning-notes/README.md](../documents/learning-notes/README.md)。
- [ ] 学习记录必须包含本阶段 Python 知识点、LangChain 知识点、调试命令、常见错误、日志样例和排查思路。
- [ ] 学习文档用于解释思路和调试过程，不替代代码注释。

## 13. 双代码验收要求

以下要求适用于所有开发任务：

- [ ] 本阶段修改 `src/` 中的运行版代码。
- [ ] 同步更新 [learning-code/](../../learning-code/) 中对应学习镜像代码。
- [ ] 为运行版源码补齐中文文件头。
- [ ] 为学习镜像代码补齐详细中文解释注释。
- [ ] 在 [learning-notes/README.md](../documents/learning-notes/README.md) 中补充本阶段学习记录。
- [ ] 运行测试时只针对 `src/` 和 `tests/`：`pytest`、`ruff check src tests`。
- [ ] 确认 [learning-code/](../../learning-code/) 没有被 Docker、pytest、运行入口引用。

