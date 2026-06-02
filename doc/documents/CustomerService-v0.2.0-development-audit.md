# CustomerService v0.2.0 开发审计导航页

版本号：v0.2.0
审计日期：2026-05-31
项目根目录：`D:\coding\codex-project\Agents\CustomerService`

## 说明

本文档只做两件事：

1. 说明 v0.2.0 当前完成到什么程度。
2. 指向相关计划、规格、任务、学习记录，避免审计内容散落在多个地方。

## 关联文档

- [v0.2.0 高并发开发计划](../plans/CustomerService-v0.2.0-high-concurrency-plan.md)
- [v0.2.0 高并发规格说明](../specs/customer-service-agent/v0.2.0-high-concurrency-spec.md)
- [v0.2.0 高并发任务清单](../specs/customer-service-agent/v0.2.0-high-concurrency-tasks.md)
- [v0.2.1 非 Docker 本机启动说明](CustomerService-v0.2.1-local-dev-without-docker.md)
- [v0.2.2 工程评审](CustomerService-v0.2.2-engineering-review.md)
- [学习记录索引](learning-notes/README.md)

## 当前结论

v0.2.0 的核心高并发基础结构已经完成，包含：

- Redis-backed queue / store / limiter。
- 主应用按 `src.customer_service.main:app` 统一入口挂载。
- worker 独立入口与消费循环。
- 非 Docker 本机启动脚本。
- 真正的 Redis integration 测试框架。

当前还没有完成的部分，主要是环境验收，不是代码缺口：

- Docker daemon 实机 build / run。
- Docker Compose 联动验收。
- Redis server 可用环境下的 integration 实机执行。

## 已完成能力

- [x] RedisTaskStore
- [x] RedisTaskQueue
- [x] RedisConcurrencyLimiter
- [x] `create_app` 的 `redis_queue` 装配
- [x] worker 独立入口
- [x] 非 Docker 本机启动脚本
- [x] 真正 Redis integration 测试框架

## 未完成项

| 项目 | 状态 | 后续动作 |
| --- | --- | --- |
| Docker build / run | 未执行 | Docker daemon 可用后再做实机验证 |
| Docker Compose 联动 | 未执行 | 验证 redis / api / worker 联动 |
| 真正 Redis server 集成 | 环境未满足 | 启动 Redis 后执行 `python -m pytest -q -m integration` |

## 推荐阅读顺序

1. [v0.2.0 高并发开发计划](../plans/CustomerService-v0.2.0-high-concurrency-plan.md)
2. [v0.2.0 高并发规格说明](../specs/customer-service-agent/v0.2.0-high-concurrency-spec.md)
3. [v0.2.0 高并发任务清单](../specs/customer-service-agent/v0.2.0-high-concurrency-tasks.md)
4. [v0.2.1 非 Docker 本机启动说明](CustomerService-v0.2.1-local-dev-without-docker.md)
5. [学习记录索引](learning-notes/README.md)

## 验证命令

```powershell
python -m pytest -q tests/test_app_factory.py tests/test_worker_entry.py tests/test_redis_backed_concurrency.py
python -m pytest -q -m integration
python -m ruff check src/customer_service/api/chat.py src/customer_service/main.py src/customer_service/worker.py src/customer_service/concurrency tests/test_app_factory.py tests/test_worker_entry.py tests/test_redis_backed_concurrency.py
```

## 结论

v0.2.0 的功能开发部分已经落地，当前更适合按“可运行、可验证、可继续加固”的方式推进，而不是按“尚未开始”的方式理解。
