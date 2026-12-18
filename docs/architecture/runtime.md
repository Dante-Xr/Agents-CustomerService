# 运行链路

## 同步对话

1. 客户端调用 `POST /v1/chat`，携带 Bearer token 或 HMAC 认证和 tenant。
2. 路由校验身份与租户边界；启用时由内存限流中间件限制请求。
3. `CustomerAgent` 依次执行 `rule -> template -> knowledge -> llm -> fallback`。
4. 规则、模板或知识命中时不调用 LLM；LLM 超时时返回安全 fallback。

证据：`src/customer_service/api/chat.py`、`src/customer_service/security/`、`src/customer_service/service/customer_agent.py`。

## 异步任务

当配置为 `redis_queue` 且 Redis 健康时，LLM 类请求入 Redis 队列。worker 读取任务，获取全局和租户并发令牌，执行后写入结果；失败可重试或进入 dead letter，processing 任务可恢复。Redis 不可用时，规则回复仍可用，LLM 类请求按降级策略处理。

证据：`src/customer_service/concurrency/queue.py`、`redis_store.py`、`limiters.py`、`worker.py`、`tests/test_redis_backed_concurrency.py`。

## 外部依赖与配置边界

- Redis URL、API token、HMAC secret 和 LLM key 只从环境变量读取；配置文件保存时禁止写入 secret。
- `/health`、`/live`、`/ready` 反映服务与 Redis 状态；`/metrics`、trace、Langfuse 边界均由可选配置控制。
- 内置 `/admin` 和配置 API 仅在 `admin_ui` 启用时挂载，并使用独立 admin token。

证据：`core/config.py`、`main.py`、`api/admin_config.py`。
