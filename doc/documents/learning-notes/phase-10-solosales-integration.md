# 阶段 10 学习记录：SoloSales 集成

版本：v0.1.0
开发日期：2026-05-27
关联任务：阶段 10 - SoloSales 集成

## 本阶段目标

本阶段实现 CustomerService 与 SoloSales 的安全代理集成。SoloSales 是基于 Next.js、Prisma、Better Auth、Upstash Redis 的独立站电商系统。CustomerService 不替代 SoloSales 的业务系统，而是作为安全隔离的 AI 推理与客服回复服务接入。

完成内容：

- SoloSales 侧保留 `/api/chat` 作为前端入口。
- SoloSales 负责鉴权、数据查询和脱敏。
- CustomerService 只接收最小安全上下文。
- 新增 SoloSales 知识库只读接口 `/api/ai/knowledge/search`。

## Python 知识点

### 1. 安全代理模式

CustomerService 与 SoloSales 的集成采用安全代理模式：

```text
用户浏览器 -> SoloSales /api/chat -> CustomerService /v1/chat -> LLM Provider
```

SoloSales 职责：

- 使用 Better Auth 服务端 session 获取真实用户。
- 不信任客户端传入的 `userId` 或 `userEmail`。
- 识别 intent，按权限查询订单、商品、知识库。
- 对上下文执行脱敏和字段 allowlist。
- 调用 CustomerService。
- 保存 `Conversation` 和 `ChatMessage`。
- 服务不可用时返回本地 fallback，并提示转人工。

### 2. Allowlist 字段策略

只允许发送给 CustomerService 的安全字段：

- `tenant_id`
- `is_logged_in`
- `user_id`
- `order_id`
- `order_status`
- `tracking_number`
- `product_name`
- `product_price`

禁止字段：完整邮箱、手机号、地址、支付流水、API key、内部备注。

### 3. 宿主站知识库接口

SoloSales 新增只读知识库接口：

```http
POST /api/ai/knowledge/search
Authorization: Bearer <SERVICE_TOKEN>
Content-Type: application/json

{
  "query": "退货政策",
  "locale": "zh-CN",
  "limit": 5
}
```

响应只返回 `KnowledgeBase.status = PUBLISHED` 的内容。

## FastAPI 知识点

### 1. HandoffAdapter

`HandoffAdapter` 处理需要人工客服的场景：

- `response_only`：只在响应中返回 `requires_human=true`。
- `host_ticket_api`：调用宿主站工单 API。
- `webhook`：调用外部客服系统 webhook。

### 2. StoreAdapter

StoreAdapter 支持的宿主站类型：

- `mock`：本地演示数据。
- `http`：通用 HTTP 宿主站接口。
- `solosales`：SoloSales 默认字段契约和接口封装。

## 调试命令

健康检查：

```bash
curl http://127.0.0.1:8001/health
```

SoloSales 知识库搜索测试：

```bash
curl -X POST http://localhost:3000/api/ai/knowledge/search \
  -H "Authorization: Bearer <SERVICE_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"query": "退货政策", "locale": "zh-CN", "limit": 5}'
```

## 常见错误与排查

### 1. 订单查询返回空

检查是否正确使用 Better Auth session 获取用户身份。客户端传入的 `userId` 不可信。

### 2. 知识库搜索无结果

确认 SoloSales 侧知识库状态为 `PUBLISHED`，草稿和归档内容不会返回。

### 3. LLM 承诺了无法执行的操作

检查 allowlist 字段策略。LLM 不得承诺已退款、已取消订单、已改价、已发货等真实业务动作。
