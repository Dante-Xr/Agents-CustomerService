# 阶段 10 学习记录：SoloSales 集成

- 版本：v0.1.0
- 开发日期：2026-05-27
- 关联任务：阶段 10 - SoloSales 集成

## 本阶段目标

把 CustomerService 接入 SoloSales 的安全代理链路。SoloSales 负责前端、登录态、数据权限和业务上下文，CustomerService 负责客服推理和回答。

这一阶段的目标是把两边边界讲清楚，让宿主站不会把敏感数据和业务逻辑全塞进客服服务。

## 本次完成内容

- 明确 SoloSales 作为宿主站的接入方式。
- 明确 CustomerService 只接收最小安全上下文。
- 明确 allowlist / denylist 字段策略。
- 新增 SoloSales 对接说明和相关学习内容。

## 涉及文件

- [README.md](D:/coding/codex-project/Agents/CustomerService/README.md)
- [doc/documents/learning-notes/phase-04-security-redaction.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-04-security-redaction.md)
- [src/customer_service/adapters/solosales.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/adapters/solosales.py)
- [src/customer_service/adapters/knowledge_host.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/adapters/knowledge_host.py)

## Python 知识点

### 1. 安全代理模式

CustomerService 和 SoloSales 的集成采用安全代理模式：

```text
用户浏览器 -> SoloSales /api/chat -> CustomerService /v1/chat -> LLM Provider
```

SoloSales 负责：

- 使用 Better Auth session 获取真实用户。
- 判断用户是否有权限访问订单。
- 只向客服服务传 allowlist 字段。

CustomerService 负责：

- 校验服务间认证。
- 二次脱敏日志和 prompt 输入。
- 拒绝 denylist 字段。

### 2. Allowlist 字段策略

允许发给 CustomerService 的字段通常包括：

- `tenant_id`
- `is_logged_in`
- `user_id`
- `order_id`
- `order_status`
- `tracking_number`
- `product_name`
- `product_price`

不允许的字段包括：

- 完整邮箱
- 手机号
- 地址
- 支付流水
- API key
- 内部备注

## SoloSales 接口知识点

SoloSales 的知识库只读接口约定类似：

```http
POST /api/ai/knowledge/search
Authorization: Bearer <SERVICE_TOKEN>
Content-Type: application/json
```

只返回 `PUBLISHED` 的知识内容，草稿和归档内容都不应返回。

## FastAPI 知识点

### 1. `HandoffAdapter`

`HandoffAdapter` 处理需要人工客服的场景，可以通过不同策略向宿主站回传“需要人工处理”的信号。

### 2. `StoreAdapter`

`StoreAdapter` 用来适配宿主站不同类型的存储或知识接口，避免业务层直接依赖某一种实现。

## 调试命令

```powershell
curl http://127.0.0.1:8001/health
curl -X POST http://localhost:3000/api/ai/knowledge/search -H "Authorization: Bearer <SERVICE_TOKEN>" -H "Content-Type: application/json" -d "{\"query\":\"退货政策\",\"locale\":\"zh-CN\",\"limit\":5}"
```

## 常见错误

### 1. 订单查询返回空

检查是否真的通过 Better Auth session 获取了用户身份，不要信任前端直接传的 `userId`。

### 2. 知识库搜索无结果

检查 SoloSales 知识库状态是否为 `PUBLISHED`，草稿和归档内容不会返回。

### 3. LLM 承诺了无法执行的操作

检查 allowlist 字段策略，避免把真实退款、发货、取消订单等操作交给模型编造。

## 排查思路

先区分“用户权限问题”“知识库状态问题”和“字段允许范围问题”。不要把安全边界和业务边界混在一起。

## 验收结果

本阶段明确了 SoloSales 和 CustomerService 的安全集成边界，为后续正式接入宿主站打下了基础。
