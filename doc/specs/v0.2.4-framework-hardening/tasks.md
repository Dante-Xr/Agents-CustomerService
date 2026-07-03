# CustomerService v0.2.4 Framework Hardening 任务清单

版本：v0.2.4  
任务日期：2026-06-12  
关联规格：[v0.2.4-framework-hardening-spec.md](./v0.2.4-framework-hardening-spec.md)  
前置版本：[v0.2.3 管理配置页与问答测试台任务清单](./v0.2.3-admin-config-console-tasks.md)

## Milestone 1：队列与并发可靠性修复

目标：修复 Redis 队列和 LLM 并发控制的原子性与一致性边界。

文件范围：

- `src/customer_service/concurrency/`
- `tests/`
- `learning-code/customer_service/concurrency/`

验收点：

- Redis LLM limiter 具备原子 acquire / release。
- rejected 任务状态一致。
- retry 与 dead letter 语义一致。
- processing queue 有恢复机制。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：需要 Redis。

## Milestone 2：HMAC 防重放与 tenant 绑定增强

目标：增强公开 API 的认证边界和多租户隔离边界。

文件范围：

- `src/customer_service/security/`
- `src/customer_service/api/`
- `tests/`
- `learning-code/customer_service/security/`

验收点：

- HMAC 增加时间窗校验。
- HMAC 增加 nonce 或签名摘要去重。
- tenant 不再只依赖请求体。
- 失败响应保持统一，不泄露内部认证细节。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：建议 Redis，可选本地伪实现测试。

## Milestone 3：请求级限流接入

目标：为管理 API 和公开对话入口增加请求级限流保护。

文件范围：

- `src/customer_service/main.py`
- `src/customer_service/api/`
- `src/customer_service/core/config.py`
- `tests/`
- `learning-code/customer_service/api/`

验收点：

- 引入 `slowapi` 或等价限流能力。
- `/v1/chat` 可受限流保护。
- `/v1/admin/*` 可受限流保护。
- 不替换现有 RedisConcurrencyLimiter。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：生产推荐 Redis，测试可模拟。

## Milestone 4：Prometheus 指标接入

目标：补齐标准 HTTP 指标暴露能力。

文件范围：

- `src/customer_service/main.py`
- `src/customer_service/core/config.py`
- `tests/`
- `learning-code/customer_service/main.py`

验收点：

- 新增 `/metrics`。
- 默认可关闭。
- 不改变 `/v1/metrics/concurrency` 响应结构。
- 可暴露 HTTP 请求数、状态码和延迟指标。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 5：OpenTelemetry trace 接入

目标：补齐标准 trace 链路，覆盖 API、Redis、worker 和 LLM 调用路径。

文件范围：

- `src/customer_service/main.py`
- `src/customer_service/worker.py`
- `src/customer_service/core/config.py`
- `tests/`
- `learning-code/customer_service/`

验收点：

- OTel 默认可关闭。
- 启用后可为 FastAPI 入口生成 trace。
- 启用后不影响现有业务响应。
- 审计日志和 trace 可建立基础关联。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 6：Langfuse 可选 LLM tracing

目标：为 LLM 调用增加脱敏后的追踪与成本观测能力。

文件范围：

- `src/customer_service/llm/`
- `src/customer_service/service/`
- `src/customer_service/core/config.py`
- `tests/`
- `learning-code/customer_service/llm/`

验收点：

- Langfuse 为可选能力。
- 默认不采集原始 message / context。
- 可记录 provider、model、answer_mode、intent、latency、token / cost。
- 未配置时行为为零侵入。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 7：CustomerAgent 主链路补齐

目标：将当前问答主链路补齐为显式流水线。

文件范围：

- `src/customer_service/service/`
- `src/customer_service/templates/`
- `src/customer_service/knowledge/`
- `src/customer_service/adapters/`
- `tests/`
- `learning-code/customer_service/service/`

验收点：

- 默认主链路调整为 `rule -> template -> knowledge -> llm -> fallback`。
- 规则短路仍为第一优先级。
- 模板命中时可直接返回。
- 知识库命中时可返回知识型答案或补充上下文。
- fallback 仍保留。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 8：配置写锁与审计增强

目标：增强配置保存互斥控制和审计字段完整性。

文件范围：

- `src/customer_service/admin/`
- `src/customer_service/api/admin_config.py`
- `src/customer_service/core/config.py`
- `tests/`
- `learning-code/customer_service/admin/`

验收点：

- 配置写入采用文件锁或等价互斥方案。
- 审计日志增加 request_id、tenant_id、task_id、config hash 或等价字段。
- 不记录 secret 明文。
- 失败场景有明确日志结果。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 9：RQ 适配可行性预留

目标：为后续可能的 RQ adapter 做接口预留，但不在本阶段替换默认队列。

文件范围：

- `src/customer_service/concurrency/`
- `tests/`
- `learning-code/customer_service/concurrency/`

验收点：

- 当前队列边界保持清晰。
- 可抽象出后续 RQ adapter 所需接口。
- 本阶段默认仍使用现有 Redis queue。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 10：LangGraph 未来演进接口预留

目标：为未来复杂售前 / 售后业务流程引入 LangGraph 预留清晰迁移边界。

文件范围：

- `src/customer_service/service/`
- `src/customer_service/schemas/`
- `tests/`
- `learning-code/customer_service/service/`

验收点：

- 本阶段不引入 LangGraph 运行时。
- 抽象 `rule/template/knowledge/llm/fallback` 的 step 边界。
- 预留 tool invocation 边界。
- 预留人工审批节点语义。
- 预留状态恢复点语义。
- 验收标准是后续可迁移，而不是本阶段已经 graph 化。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 11：RAG adapter 预留接口

目标：为未来引入 LlamaIndex、Haystack 或其他检索框架预留 adapter 边界。

文件范围：

- `src/customer_service/knowledge/`
- `src/customer_service/adapters/`
- `tests/`
- `learning-code/customer_service/knowledge/`

验收点：

- 当前本地知识库和宿主知识库边界保持清晰。
- 可定义统一的 retrieval result 结构。
- 本阶段不整体迁移到 LlamaIndex 或 Haystack。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。

## Milestone 12：测试补齐

目标：为 v0.2.4 的安全、可靠性、观测和主链路增强补齐测试。

文件范围：

- `tests/`

验收点：

- 原子限流有测试。
- processing 恢复有测试。
- HMAC 防重放有测试。
- 限流有测试。
- `/metrics` 行为有测试。
- Langfuse 默认脱敏有测试。
- `CustomerAgent` 新流水线路径有测试。
- 是否同步 `learning-code/`：否。
- 是否更新 learning-notes：否。
- 是否要求 Redis / 外部服务环境：部分测试需要 Redis。

## Milestone 13：learning-code 与学习文档同步

目标：保持运行版、学习镜像和学习文档三层交付一致。

文件范围：

- `learning-code/customer_service/`
- `doc/documents/learning-notes/`
- `README.md`

验收点：

- 运行版新增能力同步到 `learning-code/`。
- 学习文档解释为什么当前不立即引入 LangGraph。
- 学习文档说明何时从问答型客服演进到售前 / 售后流程自动化。
- README 补充 v0.2.4 的框架引入边界说明。
- 是否同步 `learning-code/`：是。
- 是否更新 learning-notes：是。
- 是否要求 Redis / 外部服务环境：否。
