# CustomerService v0.2.2 工程评审报告

版本：v0.2.2
评审日期：2026-06-01
项目根目录：`D:\coding\codex-project\Agents\CustomerService`
评审来源：engineering-backend-architect、engineering-security-engineer、engineering-sre

## 总体结论

CustomerService 已经形成 API、worker、Redis 队列、任务状态、并发令牌、规则直答、非 Docker 本机启动和真实 Redis integration 测试框架等基础能力。

当前版本仍不能按生产级“100000+ 高并发智能客服服务”理解。100000+ 更准确地说是连接和排队会话目标，不是 100000 个 LLM 任务同时执行。下一阶段应优先补齐认证、Redis 原子性、异步 I/O、可靠消费、实时健康检查、可观测性、压测和容量规划。

## 架构视角

优点：

- 模块边界清楚，`api`、`concurrency`、`service`、`adapters`、`knowledge`、`llm`、`security` 已形成分层。
- FastAPI 应用装配集中在 `src/customer_service/main.py`，便于测试注入。
- Chat API 已区分规则直答和 LLM 入队。
- Redis queue、store、limiter 已拆成独立模块。
- worker 已有独立入口。
- 宿主站知识库和 SoloSales adapter 已有协议化入口。
- v0.2.1 已补齐非 Docker 本机启动方案。

风险：

- async API 中仍有同步 Redis 和 LLM 路径，可能阻塞 event loop。
- Redis queue 和 limiter 不是原子操作。
- worker 缺少可靠消费、重试、死信队列、心跳和优雅停止。
- 取消任务语义不完整。
- 真实 LLM provider 和宿主站知识库 adapter 尚未完整接入主链路。
- tenant 隔离缺少认证上下文绑定。
- 源码和文档存在中文乱码。
- 版本号在包元数据、配置、Docker tag 和文档之间不一致。

## 安全视角

优点：

- 已有 bearer token 和 HMAC 校验工具。
- 配置层通过环境变量读取服务 token 和 HMAC secret。
- 已有 PII 脱敏模块。
- 模板系统已有 allowlist 和 denylist 字段策略。
- SoloSales adapter 已使用 Bearer token 调用宿主站接口。
- 默认未开启宽松 CORS。

风险：

- 认证函数尚未接入公开 API。
- HMAC 缺少时间窗口、防重放 nonce、method/path/tenant/body hash 绑定。
- `tenant_id` 来自请求体或 query 参数，未与认证身份绑定。
- Redis idempotency key 可能包含用户原始 message。
- Redis 中明文保存 message、context 和结果。
- 脱敏模块尚未进入入队、Redis 写入和 LLM 调用主链路。
- LLM prompt/data 泄露防护不足。
- 宿主站 adapter 缺少 host URL allowlist 和 HMAC 双向签名。
- 管理 API 模块本身没有认证依赖。
- 缺少端到端安全测试矩阵。

## SRE 视角

优点：

- API、worker、Redis 队列和并发令牌已拆开。
- 100000+ 目标已被定义为连接/排队会话能力。
- Redis 不可用时已有降级策略雏形。
- Docker 和非 Docker 两条启动路径都存在。
- 已有 `/v1/metrics/concurrency` 基础指标接口。
- 已有真实 Redis integration 测试框架。

风险：

- `/health` 中 Redis 状态是启动快照，不是实时健康检查。
- 同步 Redis 操作可能阻塞 async API。
- Redis 运行中断连缺少统一捕获和熔断。
- worker 使用 `lpop` 后如果崩溃，任务可能离开队列但未完成。
- worker 缺少顶层异常保护、指数退避、SIGTERM 优雅退出和 heartbeat。
- 可观测性不足，缺少吞吐、失败率、拒绝数、等待时间、最老任务年龄、Redis 延迟、LLM 耗时、降级次数和重试次数。
- `scripts/dev/smoke_chat.ps1` 可能读取了错误的响应字段路径。
- Docker Compose 示例还不是生产拓扑。
- 压测仍是本地内存模拟，不是 HTTP + Redis + worker 全链路压测。

## P0 行动清单

1. 修复 `scripts/dev/smoke_chat.ps1` 响应字段路径，读取 `$chat.data.answer_mode` 和 `$metrics.data.queue_length`。
2. 给 `/v1/chat`、`/v1/tasks/*`、`/v1/metrics/*` 增加统一认证 dependency。
3. 引入 `SecurityContext`，将 tenant 与认证身份绑定。
4. 修复 Redis idempotency key 泄露，使用 HMAC/SHA-256 hash，不在 key 中保存原始 message。
5. 将 Redis queue 入队、幂等、全局队列计数、租户队列计数改为原子操作。
6. 将 Redis LLM limiter 获取令牌改为原子操作。
7. 处理 async API 中的同步 Redis 阻塞，优先考虑 `redis.asyncio`。
8. 修复 worker 可靠消费语义，引入 processing queue、ack、visibility timeout、retry 和 dead letter queue。
9. 拆分 `/live` 和 `/ready`，readiness 实时检查 Redis。
10. 入队、写 Redis、调用 LLM 前执行脱敏和字段过滤。

## P1 行动清单

1. 将 `LLMConfig -> create_chat_model()` 接入真实生产链路。
2. 将宿主站知识库 adapter 接入 Agent 检索链路。
3. HMAC 增加防重放能力。
4. worker 增加 heartbeat、worker id、SIGTERM 优雅退出和指数退避。
5. metrics 增加吞吐、失败率、拒绝数、降级数、等待时间、Redis 延迟、LLM 耗时。
6. 增加任务元数据：`created_at`、`updated_at`、`started_at`、`finished_at`、`attempt_count`、`deadline`、`trace_id`。
7. 为 SoloSales adapter 增加 host URL allowlist、HMAC 双签名或 JWT/mTLS。
8. 增加端到端安全测试矩阵。
9. 增加 HTTP API、Redis、worker 全链路压测脚本。
10. 完善 Docker Compose 运维配置。

## P2 行动清单

1. 修复源码和文档中的中文乱码。
2. 统一版本号：`pyproject.toml`、`config.yaml.example`、Docker tag、README。
3. Redis key 命名集中管理。
4. 增加 Bash/Linux 本机启动和 systemd 示例。
5. 建立容量规划文档。
6. 明确 CORS allowlist 策略。
7. 增加弱密钥启动检查。
8. 梳理 import/package 约定。

## 建议执行顺序

1. 修复 `smoke_chat.ps1` 字段路径。
2. 增加 API 认证测试，先让未认证请求返回 401。
3. 实现统一认证 dependency。
4. 实现 Redis idempotency key hash 化。
5. 增加 Redis key 不含 PII 的测试。
6. 改造 Redis queue 和 limiter 原子性。
7. 增加 `/live` 和 `/ready`。
8. 改造 worker 可靠消费。

## 验收标准

- 未认证访问公开 API 返回 401。
- 跨 tenant 请求返回 403 或明确拒绝。
- Redis key 中不包含原始 message、邮箱、手机号、订单号、token。
- Redis queue 和 limiter 在并发测试中不突破配置上限。
- Redis 运行中断连时 API 返回 fallback、rejected 或 503，不出现未处理异常。
- `/live` 和 `/ready` 能反映进程和依赖的不同状态。
- worker 崩溃后任务可恢复或进入重试/死信流程。
- 本机 `smoke_chat.ps1` 能正确读取 `{ success, data }` 响应。
