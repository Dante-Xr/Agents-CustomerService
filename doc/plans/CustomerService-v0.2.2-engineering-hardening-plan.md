# CustomerService v0.2.2 工程加固开发计划

版本：v0.2.2
计划日期：2026-06-01
计划来源：架构、安全、SRE 三视角评审


## 关联文档
- [工程加固规格说明](../specs/customer-service-agent/v0.2.2-engineering-hardening-spec.md)
- [工程加固任务清单](../specs/customer-service-agent/v0.2.2-engineering-hardening-tasks.md)
- [工程评审](../documents/CustomerService-v0.2.2-engineering-review.md)

## 当前状态

v0.2.2 已经从“工程问题识别”推进到“可执行加固清单”阶段。当前最重要的是把 P0 行动项按顺序落地，尤其是认证、SecurityContext、Redis 原子性、async 阻塞和 worker 可靠消费。

## 下一步

下一步应直接跟随 [工程加固规格说明](../specs/customer-service-agent/v0.2.2-engineering-hardening-spec.md) 与 [工程加固任务清单](../specs/customer-service-agent/v0.2.2-engineering-hardening-tasks.md) 执行，并以 [工程评审](../documents/CustomerService-v0.2.2-engineering-review.md) 作为优先级依据。
## 阶段目标

v0.2.2 的目标是把 CustomerService 从“功能可演示、高并发结构雏形”推进到“具备基础安全边界、可靠队列语义和可运行性基线”的状态。

本阶段不追求一次性完成全部云原生能力，也不承诺完成 100000+ 真实压测。v0.2.2 优先解决会影响后续开发正确性的基础问题。

## 范围内

- 修复本机冒烟脚本字段路径。
- 为公开 API 增加统一认证 dependency。
- 引入 `SecurityContext`，建立 tenant 和认证身份绑定。
- 修复 Redis idempotency key 明文泄露。
- 增加 Redis key 不含 PII 的测试。
- 为 Redis queue 和 limiter 设计原子化实现。
- 拆分 `/live` 和 `/ready`。
- 设计 worker 可靠消费语义。
- 更新学习文档和开发文档。

## 范围外

- 不在 v0.2.2 承诺完整 K8s、API Gateway、HPA、Prometheus。
- 不在 v0.2.2 承诺完成 100000+ 全链路压测。
- 不在 v0.2.2 强制安装 Docker daemon。
- 不在 v0.2.2 改造全部 LangChain prompt 安全策略，但会为后续预留边界。

## Milestone

### M1：修复本机验收脚本

目标：修复 `scripts/dev/smoke_chat.ps1` 对 API 响应字段的读取路径。

文件范围：

- `scripts/dev/smoke_chat.ps1`
- `tests/test_local_dev_scripts.py`

验收点：

- 脚本检查 `$chat.data.answer_mode`。
- 脚本检查 `$metrics.data.queue_length`。
- 静态测试覆盖字段路径。

### M2：API 认证基线

目标：公开 API 默认需要认证，未认证请求返回 401。

文件范围：

- `src/customer_service/security/`
- `src/customer_service/api/chat.py`
- `src/customer_service/api/tasks.py`
- `src/customer_service/api/metrics.py`
- `src/customer_service/main.py`
- `tests/`

验收点：

- 未认证访问 `/v1/chat` 返回 401。
- 未认证访问 `/v1/tasks/{task_id}` 返回 401。
- 未认证访问 `/v1/metrics/concurrency` 返回 401。
- 测试环境可显式注入认证配置。

### M3：SecurityContext 与 tenant 绑定

目标：tenant 不再只信任请求体，而由认证上下文约束。

文件范围：

- `src/customer_service/security/`
- `src/customer_service/api/`
- `tests/`

验收点：

- token 或签名上下文中包含 tenant。
- 请求 tenant 与认证 tenant 不一致时拒绝。
- 支持 service role 或 admin role 的扩展设计。

### M4：Redis key 安全化

目标：Redis idempotency key 不包含原始用户消息或敏感字段。

文件范围：

- `src/customer_service/api/chat.py`
- `src/customer_service/concurrency/queue.py`
- `src/customer_service/security/`
- `tests/`

验收点：

- Redis key 中不出现原始 message。
- Redis key 中不出现邮箱、手机号、订单号、token。
- 幂等行为保持不变。

### M5：Redis 原子性设计与实现

目标：队列容量检查、租户容量检查、幂等写入和 LLM 并发令牌获取具备原子性。

文件范围：

- `src/customer_service/concurrency/queue.py`
- `src/customer_service/concurrency/limiters.py`
- `tests/test_redis_backed_concurrency.py`
- `tests/test_real_redis_integration.py`

验收点：

- 并发入队不会突破全局队列上限。
- 并发入队不会突破单租户队列上限。
- 并发获取 LLM token 不会突破全局或租户上限。

### M6：实时健康检查

目标：拆分进程存活和依赖就绪。

文件范围：

- `src/customer_service/main.py`
- `src/customer_service/concurrency/redis_client.py`
- `tests/`

验收点：

- `/live` 返回进程存活。
- `/ready` 实时检查 Redis。
- Redis 不可用时 readiness 能准确反映不可用。

### M7：worker 可靠消费设计

目标：为 worker 加入 processing queue、ack、visibility timeout、retry 和 dead letter queue 的设计与第一版实现。

文件范围：

- `src/customer_service/concurrency/queue.py`
- `src/customer_service/concurrency/worker.py`
- `src/customer_service/worker.py`
- `tests/`

验收点：

- worker 执行前重新读取任务状态。
- 已取消任务不会继续调用 LLM。
- worker 崩溃后任务不会静默丢失。
- 超过最大重试次数进入 dead letter。

## 文档要求

- 每个阶段继续同步 [学习记录索引](../documents/learning-notes/README.md)。
- 运行版代码保持中文文件头。
- 学习镜像代码继续按 `learning-code/` 同步。
- 本阶段新增安全和 SRE 术语解释，方便学习 Python/FastAPI/LangChain/Redis 的工程化实践。

## 测试计划

```powershell
python -m pytest -q
python -m pytest -q -m integration
python -m ruff check src tests scripts
git diff --check
```

如果 Redis server 不可用，`-m integration` 允许 skip，但必须在文档中记录当前环境状态。
