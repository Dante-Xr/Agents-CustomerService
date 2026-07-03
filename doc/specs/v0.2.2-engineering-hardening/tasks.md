# CustomerService v0.2.2 工程加固任务清单

版本：v0.2.2
任务日期：2026-06-02
关联规格：[v0.2.2-engineering-hardening-spec.md](./v0.2.2-engineering-hardening-spec.md)
关联计划：[CustomerService-v0.2.2-engineering-hardening-plan.md](../../plans/CustomerService-v0.2.2-engineering-hardening-plan.md)

## Milestone 1：修复本机 smoke 脚本

目标：修复 scripts/dev/smoke_chat.ps1 对 API 响应字段的读取路径，避免本机验收误判。
文件范围：
- scripts/dev/smoke_chat.ps1
- 	ests/test_local_dev_scripts.py
- [learning-notes/README.md](../../documents/learning-notes/README.md)

任务：
- [ ] 更新 smoke 脚本，读取 $chat.data.answer_mode。
- [ ] 更新 smoke 脚本，读取 $metrics.data.queue_length。
- [ ] 保留 /health 检查，后续兼容 /live 和 /ready。
- [ ] 增加静态测试，确认脚本使用 .data 字段路径。
- [ ] 补充学习记录，解释 FastAPI 响应包装结构。

验收点：

- [ ] python -m pytest -q tests/test_local_dev_scripts.py 通过。
- [ ] Redis/API 可用时 .\scripts\dev\smoke_chat.ps1 能正确执行。

## Milestone 2：API 认证基线

目标：公开 API 默认需要认证，未认证请求返回 401。
文件范围：
- src/customer_service/security/
- src/customer_service/api/chat.py
- src/customer_service/api/tasks.py
- src/customer_service/api/metrics.py
- src/customer_service/main.py
- 	ests/
- learning-code/

任务：
- [ ] 新增或扩展认证 dependency。
- [ ] 将认证 dependency 接入 /v1/chat。
- [ ] 将认证 dependency 接入 /v1/tasks/{task_id}。
- [ ] 将认证 dependency 接入 /v1/tasks/{task_id}/cancel。
- [ ] 将认证 dependency 接入 /v1/metrics/concurrency。
- [ ] 增加未认证请求返回 401 的测试。
- [ ] 同步 learning-code。
- [ ] 补充学习记录，解释 FastAPI dependency。

验收点：

- [ ] 未认证访问公开 API 返回 401。
- [ ] 携带有效 token 的请求保持原有行为。

## Milestone 3：SecurityContext 与 tenant 绑定

目标：tenant 不再只信任请求体，而由认证上下文约束。
文件范围：
- src/customer_service/security/
- src/customer_service/api/
- 	ests/
- learning-code/

任务：
- [ ] 新增 SecurityContext 数据模型。
- [ ] 从认证凭据解析 	enant_id、subject、
oles、uth_scheme。
- [ ] 在 Chat API 中校验请求 tenant 与认证 tenant 一致。
- [ ] 在 Task API 中校验 query tenant 与认证 tenant 一致。
- [ ] 为 service/admin role 预留扩展。
- [ ] 增加 tenant 不一致拒绝测试。
- [ ] 同步 learning-code。
- [ ] 补充学习记录，解释多租户认证边界。

验收点：

- [ ] tenant 不一致时返回 403 或明确拒绝。
- [ ] tenant 一致时保持原有流程。

## Milestone 4：Redis idempotency key 安全化
目标：Redis idempotency key 不包含原始用户消息或敏感字段。
文件范围：
- src/customer_service/api/chat.py
- src/customer_service/concurrency/queue.py
- src/customer_service/security/
- 	ests/
- learning-code/

任务：
- [ ] 新增幂等 key 生成函数。
- [ ] 使用规范化 JSON 构造 hash 输入。
- [ ] 使用 SHA-256 或 HMAC-SHA-256 输出 hex digest。
- [ ] 替换 Chat API 中的明文 idempotency key。
- [ ] 增加 Redis key 不含原始 message 的测试。
- [ ] 增加 Redis key 不含邮箱、手机号、订单号、token 的测试。
- [ ] 保持重复请求复用 task_id 的幂等行为。
- [ ] 同步 learning-code。
- [ ] 补充学习记录，解释 hash 与 HMAC 的区别。

验收点：

- [ ] Redis key 不含 PII。
- [ ] 幂等复用行为不回退。

## Milestone 5：Redis queue 和 limiter 原子性
目标：队列容量检查、租户容量检查、幂等写入和 LLM 并发令牌获取具备原子性。
文件范围：
- src/customer_service/concurrency/queue.py
- src/customer_service/concurrency/limiters.py
- 	ests/test_redis_backed_concurrency.py
- 	ests/test_real_redis_integration.py
- learning-code/

任务：
- [ ] 设计 Redis queue 原子入队脚本或事务。
- [ ] 原子检查全局队列上限。
- [ ] 原子检查租户队列上限。
- [ ] 原子写入任务、队列和幂等键。
- [ ] 设计 Redis limiter 原子 acquire。
- [ ] release 操作保持幂等。
- [ ] 增加并发入队不突破上限的测试。
- [ ] 增加并发获取 LLM token 不突破上限的测试。
- [ ] 同步 learning-code。
- [ ] 补充学习记录，解释 Redis Lua/事务一致性边界。

验收点：

- [ ] 并发入队不会突破全局队列上限。
- [ ] 并发入队不会突破租户队列上限。
- [ ] 并发获取 LLM token 不会突破全局或租户上限。

## Milestone 6：实时健康检查
目标：拆分进程存活和依赖就绪。
文件范围：
- src/customer_service/main.py
- src/customer_service/concurrency/redis_client.py
- 	ests/
- learning-code/

任务：
- [ ] 新增 /live。
- [ ] 新增 /ready。
- [ ] /ready 实时检查 Redis。
- [ ] 明确 /health 的兼容语义。
- [ ] 增加 Redis 可用时 readiness 测试。
- [ ] 增加 Redis 不可用时 readiness 测试。
- [ ] 同步 learning-code。
- [ ] 补充学习记录，解释 liveness 与 readiness。

验收点：

- [ ] /live 不依赖 Redis。
- [ ] /ready 能反映 Redis 不可用。
- [ ] 旧 /health 行为有兼容说明。

## Milestone 7：worker 可靠消费

目标：为 worker 加入 processing queue、ack、visibility timeout、retry 和 dead letter queue 的设计与第一版实现。
文件范围：
- src/customer_service/concurrency/queue.py
- src/customer_service/concurrency/worker.py
- src/customer_service/worker.py
- 	ests/
- learning-code/

任务：
- [ ] 增加 processing queue 或等价机制。
- [ ] 增加 ack 方法。
- [ ] 增加 visibility timeout 设计。
- [ ] 增加 retry count。
- [ ] 增加 dead letter queue。
- [ ] worker 执行前重新读取任务状态。
- [ ] 已取消任务不调用 LLM。
- [ ] worker 顶层异常不导致任务静默丢失。
- [ ] 增加取消任务跳过测试。
- [ ] 增加失败重试或 dead letter 测试。
- [ ] 同步 learning-code。
- [ ] 补充学习记录，解释可靠队列消费。

验收点：

- [ ] 已取消任务不会继续执行。
- [ ] worker 崩溃或异常不会静默丢失任务。
- [ ] 超过最大重试次数后任务进入 dead letter。

## Milestone 8：文档、版本和最终验收
目标：收尾 v0.2.2 文档、学习记录和测试结果。
文件范围：
- [README.md](../../README.md)
- doc/
- pyproject.toml
- config.yaml.example
- docker-compose.example.yml

任务：
- [ ] 更新 v0.2.2 完成状态。
- [ ] 补齐每个阶段学习记录。
- [ ] 记录 Redis integration 当前环境状态。
- [ ] 检查版本号一致性并记录差异。
- [ ] 运行完整测试。
- [ ] 运行 ruff。
- [ ] 运行 git diff --check。

验收点：

- [ ] python -m pytest -q 通过。
- [ ] python -m ruff check src tests scripts 通过。
- [ ] git diff --check 通过。
- [ ] 真实 Redis 可用时 python -m pytest -q -m integration 通过或记录环境原因。
