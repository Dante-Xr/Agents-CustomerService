# CustomerService v0.2.2 工程加固规格说明

版本：v0.2.2
规格日期：2026-06-02
关联计划：[CustomerService-v0.2.2-engineering-hardening-plan.md](../../plans/CustomerService-v0.2.2-engineering-hardening-plan.md)
关联评审：[工程评审导航页](../../documents/CustomerService-v0.2.2-engineering-review.md)

## 目标

v0.2.2 的目标是补齐 CustomerService 的基础工程安全边界、可靠队列语义和可运行性基线，让后续继续开发认证、Redis 队列、worker、宿主站知识库和 LangChain 主链路时有稳定的底座。
本版本不承诺完成完整云原生平台，也不承诺完成 100000+ 全链路压测。100000+ 在本项目中继续定义为连接和排队会话能力目标，不等同于 100000 个 LLM 任务同时执行。

## 范围

### 范围内
- 修复本机冒烟脚本对 { success, data } 响应结构的读取。
- 为公开 API 建立统一认证基线。
- 引入 SecurityContext，将 tenant 与认证身份绑定。
- 修复 Redis idempotency key 明文泄露。
- 增加 Redis key 不含 PII 的测试。
- 设计并实现 Redis queue 和 Redis limiter 的原子化能力。
- 增加 /live 和 /ready 健康检查。
- 设计 worker 可靠消费语义。
- 更新学习文档、规格文档和检查清单。

### 范围外
- 不引入 K8s、API Gateway、HPA、Prometheus。
- 不强制安装 Docker daemon。
- 不完成 100000+ 全链路压测。
- 不一次性完成全部 LangChain prompt 安全策略。
- 不把所有历史乱码文档一次性重写；只修复本阶段涉及的用户可见输出和新增文档。

## 当前问题定义

### API 安全边界不足

当前 /v1/chat、/v1/tasks/*、/v1/metrics/* 缺少统一认证 dependency。认证工具已经存在，但未接入路由。	enant_id 仍主要来自请求体或 query 参数，未与认证身份绑定。

### Redis key 存在敏感信息泄露风险

当前幂等键可能包含用户原始 message。Redis key 不应出现原始消息、邮箱、手机号、订单号、token 等敏感信息。

### Redis 并发控制不是原子操作

队列容量检查、幂等写入、租户队列计数和 LLM token 获取存在先读后写流程。多 API 实例或多 worker 并发时可能突破上限。

### worker 可靠消费不足

当前 Redis list 消费语义无法覆盖 worker 崩溃后的恢复。任务被 lpop 后，如果 worker 未完成即退出，任务可能丢失。取消任务也可能被 worker 继续执行。

### 健康检查不够实时
/health 中 Redis 状态可能是启动时快照，无法反映运行中 Redis 断连或恢复。

### 本机验收脚本可能误判

当前 API 响应结构是 { success, data }。本机 smoke 脚本必须读取 $chat.data.answer_mode 和 $metrics.data.queue_length。

## 功能规格

### 1. 本机 smoke 脚本

scripts/dev/smoke_chat.ps1 必须：
- 调用 /health 或后续 /live、/ready。
- 调用 /v1/chat。
- 以 $chat.data.answer_mode 读取回答模式。
- 调用 /v1/metrics/concurrency。
- 以 $metrics.data.queue_length 读取队列长度。
- 当 Redis 不可用或 API 未启动时返回清晰错误。

### 2. 统一认证 dependency

公开 API 默认需要认证：

- POST /v1/chat
- GET /v1/tasks/{task_id}
- POST /v1/tasks/{task_id}/cancel
- GET /v1/metrics/concurrency

未认证请求必须返回 401。认证失败不得泄露 token、签名内容或内部配置。

### 3. SecurityContext

新增 SecurityContext 概念，至少包含：

- 	enant_id
- subject
-
oles
- uth_scheme

请求中携带的 tenant 必须与 SecurityContext.tenant_id 一致。后续 admin/service role 可通过
oles 扩展。

### 4. Redis idempotency key hash 化
幂等键生成规则：

- 输入使用规范化 JSON。
- 字段至少包含 tenant、message、locale 或其他幂等维度。
- 输出使用 SHA-256 或 HMAC-SHA-256 hex digest。
- Redis key 中不得包含原始 message。
- Redis key 中不得包含邮箱、手机号、订单号、token 等敏感信息。

### 5. Redis queue 原子性
Redis queue 入队必须在一个原子操作内完成：
- 检查幂等键。
- 检查全局队列长度。
- 检查租户队列长度。
- 保存任务。
- 写入队列。
- 写入幂等键。

优先实现方式：
- Redis Lua script。
- 如果短期不使用 Lua，必须使用事务并在文档中记录一致性边界。

### 6. Redis limiter 原子性
LLM token 获取必须在一个原子操作内完成：
- 检查 token 是否已存在。
- 检查全局 token 数量。
- 检查租户 token 数量。
- 写入 token 并设置 TTL。

释放 token 必须幂等。

### 7. 健康检查
新增：
- /live：只表示进程存活。
- /ready：实时检查 Redis 和关键依赖。

保留 /health 可作为兼容入口，但应明确返回 live 和 ready 的组合状态，或文档化其兼容语义。

### 8. worker 可靠消费

worker 消费语义需要覆盖：

- processing queue 或等价机制。
- ack。
- visibility timeout。
- retry count。
- dead letter queue。
- 执行前重新读取任务状态。
- 已取消任务不得继续调用 LLM。

第一版实现可以先完成状态检查和 processing queue 设计，后续再增强完整恢复扫描。

## 安全要求

- 公开 API 默认拒绝未认证请求。
- tenant 必须由认证上下文约束。
- Redis key 不允许出现 PII。
- 写入 Redis 和调用 LLM 前必须执行必要脱敏或字段过滤。
- HMAC 后续必须支持时间窗口和防重放。
- metrics 不应在未认证状态下暴露租户活跃信息。

## 可运行性要求
- Redis 运行中断连时，API 不应出现未处理异常。
- readiness 必须能反映 Redis 不可用。
- worker 崩溃后任务不应静默丢失。
- smoke 脚本应能给出明确错误原因。

## 测试要求

必须补充或更新：

- 	ests/test_local_dev_scripts.py
- API 未认证 401 测试。
- tenant 不匹配拒绝测试。
- Redis idempotency key 不含 PII 测试。
- Redis queue 并发上限测试。
- Redis limiter 并发上限测试。
- /live 和 /ready 测试。
- worker 跳过已取消任务测试。

## 验收命令

`powershell
python -m pytest -q
python -m ruff check src tests scripts
git diff --check
`

真实 Redis 可用时追加：

`powershell
python -m pytest -q -m integration
.\scripts\dev\smoke_chat.ps1
`
