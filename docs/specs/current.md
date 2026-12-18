---
status: current
code_version: 0.1.0
evidence_cutoff: 2026-07-15
---

# 当前规格

本规格只描述当前代码与自动化测试支持的行为。v0.2.5 及以后的候选能力位于 `docs/changes/`，不属于本规格。

## 服务与配置

- REQ-0001：服务必须通过 `create_app` 构建 FastAPI 应用；`src.customer_service.production:app` 必须从配置装配正式 API，默认模块级 app 仅用于最小本地开发。
  - 证据：`src/customer_service/main.py`、`src/customer_service/production.py`
  - 验证：`tests/test_app_factory.py`
- REQ-0002：配置必须从 YAML 和环境变量合并，并要求 service token 与 HMAC secret；Redis URL 缺失时必须禁用 Redis 队列。生产配置必须声明每租户 token 环境变量映射和 HMAC nonce 要求。
  - 证据：`src/customer_service/core/config.py`
  - 验证：`tests/test_config.py`

## 对话与租户边界

- REQ-0003：`POST /v1/chat` 必须要求认证并绑定 tenant；跨租户身份不匹配必须拒绝。
  - 证据：`src/customer_service/api/chat.py`、`src/customer_service/security/`
  - 验证：`tests/test_security.py`
- REQ-0004：对话必须先执行规则，再依次尝试模板、知识库、LLM 和安全 fallback；规则、模板和知识命中不得调用 LLM。
  - 证据：`src/customer_service/service/customer_agent.py`
  - 验证：`tests/test_chat_api.py`、`tests/test_rule_replies.py`
- REQ-0005：本地知识库、模板与任务结果必须按 tenant 隔离。
  - 证据：`src/customer_service/knowledge/`、`templates/`、`concurrency/`
  - 验证：`tests/test_local_knowledge.py`、`tests/test_task_store.py`

## 队列与可靠性

- REQ-0006：Redis 可用且 `concurrency.mode=redis_queue` 时，LLM 请求必须可入队、查询、取消，并由 worker 消费。
  - 证据：`src/customer_service/concurrency/queue.py`、`api/tasks.py`、`worker.py`
  - 验证：`tests/test_worker.py`、`tests/test_task_api.py`
- REQ-0007：Redis 队列必须实施全局与租户容量限制、幂等复用、processing 恢复，以及全局与租户 LLM 并发限制。
  - 证据：`concurrency/queue.py`、`limiters.py`、`redis_store.py`
  - 验证：`tests/test_redis_backed_concurrency.py`、`tests/test_queue_backpressure.py`
- REQ-0008：Redis 不可用时，规则回复仍可返回；需要 LLM 的请求必须按降级策略安全处理。
  - 证据：`src/customer_service/concurrency/degradation.py`
  - 验证：`tests/test_degradation.py`、`tests/test_app_factory.py`

## 管理、安全与可观测性

- REQ-0009：管理配置 API 必须使用独立 admin token、脱敏 secret、拒绝配置根目录外写入，并在 host-managed 模式下只读。
  - 证据：`src/customer_service/api/admin_config.py`
  - 验证：`tests/test_admin_config_console.py`
- REQ-0010：系统必须支持 Bearer 与 HMAC 认证、防重放、敏感字段脱敏和请求限流；生产 token 映射必须由服务端确定 tenant，HMAC 必须绑定 method、path、query、tenant 与 nonce。
  - 证据：`src/customer_service/security/`、`config.yaml.example`
  - 验证：`tests/test_security.py`、`tests/test_limiters.py`
- REQ-0011：服务必须提供 `/health`、`/live`、`/ready`；Redis 队列关闭时 readiness 不得因 Redis disabled 失败。Prometheus 指标、trace context 与脱敏 LLM tracing 为可配置能力，Prometheus 端点必须认证。
  - 证据：`main.py`、`observability/`、`service/llm_tracing.py`
  - 验证：`tests/test_health.py`、`tests/test_app_factory.py`、`tests/test_chat_api.py`

## 已知限制

- REQ-0012：运行时可按配置装配 fake、OpenAI、Gemini、DeepSeek、GLM 或 MiniMax 的既有 LangChain 调用边界；Provider 抽象、LiteLLM、Proxy、语义路由及向量检索尚未实现。
  - 证据：`src/customer_service/runtime.py`、`src/customer_service/llm/factory.py`
  - 验证：`tests/test_llm_factory.py`、`tests/test_retrieval_ports.py`
- REQ-0013：包版本 `0.1.0`、运行时 `v0.2.2` 与功能阶段 v0.2.4 不一致；当前无 Git tag，因此不能视为已正式发布。
  - 证据：`pyproject.toml`、`src/customer_service/__init__.py`、`docs/releases/manifest.json`
