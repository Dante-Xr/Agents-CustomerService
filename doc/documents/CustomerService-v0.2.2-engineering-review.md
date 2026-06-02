# CustomerService v0.2.2 工程评审导航页

版本号：v0.2.2
评审日期：2026-06-01
项目根目录：`D:\coding\codex-project\Agents\CustomerService`
评审来源：`engineering-backend-architect`、`engineering-security-engineer`、`engineering-sre`

## 说明

本文档只做两件事：

1. 汇总当前工程加固阶段的结论。
2. 指向对应计划、规格、任务、学习记录，避免评审结论分散在多个文档里。

## 关联文档

- [v0.2.2 工程加固开发计划](../plans/CustomerService-v0.2.2-engineering-hardening-plan.md)
- [v0.2.2 工程加固规格说明](../specs/customer-service-agent/v0.2.2-engineering-hardening-spec.md)
- [v0.2.2 工程加固任务清单](../specs/customer-service-agent/v0.2.2-engineering-hardening-tasks.md)
- [学习记录索引](learning-notes/README.md)
- [术语约定](learning-notes/naming-and-terms.md)

## 总体结论

CustomerService 已经形成 API / worker / Redis 队列 / 任务状态 / 并发令牌 / 非 Docker 本机启动 / 真正 Redis integration 测试等基础能力。

但当前版本还不能按“生产级 100000+ 高并发客服系统”理解。更准确的口径是：

- 已完成的是连接和排队会话能力的基础结构。
- 需要继续加固的是认证、安全上下文、Redis 原子性、异步阻塞、worker 可靠消费、实时健康检查和可观测性。

## 三个视角的核心结论

### 架构视角

- 模块边界已经拆开，但主链路仍有同步阻塞风险。
- API、worker、Redis、任务状态和限流器已经具备分层雏形。
- 需要补齐统一认证、`SecurityContext`、原子队列操作和可靠消费语义。

### 安全视角

- 公共 API 需要统一认证。
- `tenant_id` 不能再信任请求体，应从认证上下文派生。
- Redis key 不能暴露原始 message、邮箱、手机号、订单号和 token。
- HMAC 仍需时间窗、防重放、method / path / body hash 绑定。

### SRE 视角

- `/live` 和 `/ready` 需要分离。
- Redis 不可用时要有清晰降级。
- worker 需要 heartbeat、SIGTERM 优雅退出、重试、死信队列和失败观测。
- `smoke_chat.ps1` 需要对齐当前 `{ success, data }` 响应结构。

## P0 行动清单

1. 修复 `scripts/dev/smoke_chat.ps1` 的响应字段读取。
2. 为 `/v1/chat`、`/v1/tasks/*`、`/v1/metrics/*` 接入统一认证。
3. 引入 `SecurityContext` 并绑定 tenant。
4. 将 Redis idempotency key 改为 hash 化实现，避免泄露原文。
5. 将 Redis queue 和 limiter 改为原子操作。
6. 处理 async API 中的同步 Redis 阻塞。
7. 改造 worker 可靠消费语义。
8. 拆分 `/live` 和 `/ready`。
9. 补齐入队、写 Redis、调用 LLM 前的脱敏和字段过滤。

## 推荐阅读顺序

1. [v0.2.2 工程加固开发计划](../plans/CustomerService-v0.2.2-engineering-hardening-plan.md)
2. [v0.2.2 工程加固规格说明](../specs/customer-service-agent/v0.2.2-engineering-hardening-spec.md)
3. [v0.2.2 工程加固任务清单](../specs/customer-service-agent/v0.2.2-engineering-hardening-tasks.md)
4. [学习记录索引](learning-notes/README.md)

## 验证命令

```powershell
python -m pytest -q
python -m pytest -q -m integration
python -m ruff check src tests scripts
git diff --check
```

## 结论

v0.2.2 的价值在于把“能跑”推进到“可加固、可审查、可继续扩展”。下一步不应再围绕概念展开，而应围绕 P0 行动清单逐项收口。
