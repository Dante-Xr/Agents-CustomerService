# CustomerService v0.2.0 高并发规格说明


## 关联文档
- [高并发开发计划](../../plans/CustomerService-v0.2.0-high-concurrency-plan.md)
- [高并发任务清单](./v0.2.0-high-concurrency-tasks.md)
- [开发审计导航页](../../documents/CustomerService-v0.2.0-development-audit.md)
## 1. 目标和边界

v0.2.0 的高并发目标是：通过 Redis 队列、任务状态、限流和背压，让服务可以承载 100000+ 同时连接或排队会话，并在 LLM、宿主站知识库、RAG 等慢操作压力过高时保持可控退化。

该目标不等同于 100000 RPS，也不等同于 100000 个 LLM 请求同时执行。LLM 并发必须受配置控制，默认全局 100、单租户 10。

## 2. v0.1.0 当前风险点

- `/v1/chat` 和 `CustomerAgent.chat` 当前为同步函数，慢调用会占用请求处理资源。
- SoloSales 宿主站知识库 Adapter 使用同步 HTTP client。
- 本地知识库默认内存仓库，不适合多进程共享状态。
- 任务状态、幂等、排队和取消能力尚未建立。
- 当前 Dockerfile 和部分历史文档存在旧入口 `app.main:app` 遗留，v0.2.0 需要统一到 `src.customer_service.main:app`。
- 单进程 uvicorn 不能作为 100000+ 连接能力的最终承载方式，需要多 worker、多副本或后续云原生扩展。

## 3. API 契约

### POST /v1/chat

用于提交客服消息。低成本规则或模板命中时可直接返回答案；需要 LLM 或慢操作时返回任务信息。

```json
{"success":true,"data":{"answer_mode":"queued","llm_used":false,"answer":null,"task_id":"task_01HXX","queue_position":12,"retry_after_seconds":2}}
```

### GET /v1/tasks/{task_id}

查询任务状态和结果。只能查询同一 tenant 下的任务。

### POST /v1/tasks/{task_id}/cancel

取消尚未完成的任务。已完成任务不可取消，只返回当前状态。

### GET /v1/metrics/concurrency

返回当前队列长度、全局 LLM 并发、租户并发和 Redis 健康状态。该接口需要服务间认证，不能公开给普通用户。

## 4. 任务状态机

任务状态包括：`queued`、`running`、`succeeded`、`failed`、`timeout`、`cancelled`、`rejected`。

## 5. Redis key 设计

```text
cs:queue:{priority}
cs:task:{task_id}
cs:rate:{tenant_id}
cs:semaphore:global
cs:semaphore:llm
cs:semaphore:tenant:{tenant_id}:llm
cs:idempotency:{tenant_id}:{request_hash}
cs:result:{task_id}
```

## 6. 默认安全阈值

```yaml
concurrency:
  mode: redis_queue
  max_global_queue_size: 100000
  max_tenant_queue_size: 5000
  max_global_llm_concurrency: 100
  max_tenant_llm_concurrency: 10
  task_ttl_seconds: 3600
  result_ttl_seconds: 3600
  enqueue_timeout_ms: 100
  dequeue_block_seconds: 2

redis:
  url_env: CUSTOMER_SERVICE_REDIS_URL
  socket_timeout_seconds: 2
  health_check_interval_seconds: 30
```

## 7. 降级策略

Redis 不可用时，规则直答和字段齐全的模板直答仍可返回；需要 LLM、宿主站知识库或长耗时操作的请求返回 fallback 或 rejected；不允许在 API 线程中绕过队列直接执行大量慢任务。

队列满时，返回标准 rejected 响应或 HTTP 429，响应包含 `retry_after_seconds`，并且不调用 LLM、不访问宿主站慢接口。

## 10. 当前实现状态（2026-05-31）

本规格中的目标分为两层：已实现层是高并发基础结构和本地内存语义；未实现层是生产级 Redis-backed queue/store/limiter，以及主应用和 worker 的真实 Redis 装配。当前代码不能被描述为已经具备 100000+ 连接/排队会话的生产承载能力。详细缺口见 [开发审计导航页](../../documents/CustomerService-v0.2.0-development-audit.md)。
