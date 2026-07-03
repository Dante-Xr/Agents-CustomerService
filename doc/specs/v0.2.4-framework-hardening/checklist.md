# CustomerService v0.2.4 Framework Hardening 检查清单

版本：v0.2.4  
检查日期：2026-06-12  
关联规格：[v0.2.4-framework-hardening-spec.md](./v0.2.4-framework-hardening-spec.md)  
关联任务：[v0.2.4-framework-hardening-tasks.md](./v0.2.4-framework-hardening-tasks.md)

## 队列可靠性检查

- [ ] Redis LLM 并发获取是原子操作。
- [ ] Redis LLM 并发释放是原子操作。
- [ ] processing queue 有恢复机制。
- [ ] worker 崩溃后任务不会静默丢失。
- [ ] rejected 任务状态可解释且一致。
- [ ] retried 任务状态可解释且一致。
- [ ] dead letter 任务状态可解释且一致。
- [ ] `/v1/tasks/{task_id}` 能反映真实状态。

## 并发与限流检查

- [ ] 请求级限流与 LLM 并发限流边界清晰。
- [ ] `/v1/chat` 可受请求级限流保护。
- [ ] `/v1/admin/*` 可受请求级限流保护。
- [ ] 现有 RedisConcurrencyLimiter 未被误替换为请求级限流逻辑。
- [ ] 限流默认配置可关闭或按配置启用。

## HMAC 防重放检查

- [ ] HMAC 校验包含时间窗。
- [ ] HMAC 校验包含 nonce 或签名摘要去重。
- [ ] 超时请求被拒绝。
- [ ] 重放请求被拒绝。
- [ ] 失败响应不泄露内部认证细节。

## tenant 隔离检查

- [ ] tenant 不再只信任请求体。
- [ ] 认证上下文与请求 tenant 不一致时拒绝。
- [ ] service token / HMAC 的租户语义明确。
- [ ] 管理身份与普通调用身份边界清晰。

## 配置写锁与备份检查

- [ ] 配置保存具备文件锁或等价互斥机制。
- [ ] 并发保存不会破坏 `config.yaml`。
- [ ] 保存前备份仍然可用。
- [ ] 保存失败不破坏旧配置。
- [ ] 备份文件纳入 secret 和权限策略。

## 审计日志检查

- [ ] 管理配置读取可审计。
- [ ] 管理配置保存可审计。
- [ ] 聊天请求可审计。
- [ ] 审计日志包含 request_id。
- [ ] 审计日志包含 tenant_id 或等价租户标识。
- [ ] 审计日志包含 task_id 或等价任务标识。
- [ ] 审计日志包含 config hash 或等价配置摘要。
- [ ] 审计日志不记录 secret 明文。
- [ ] 审计日志不记录原始 token。

## Prometheus /metrics 检查

- [ ] 新增标准 `/metrics` 端点。
- [ ] `/metrics` 默认可关闭。
- [ ] `/metrics` 不替代 `/v1/metrics/concurrency`。
- [ ] `/metrics` 可暴露 HTTP 请求数。
- [ ] `/metrics` 可暴露 HTTP 状态码维度。
- [ ] `/metrics` 可暴露请求延迟指标。

## OpenTelemetry trace 检查

- [ ] OTel 默认可关闭。
- [ ] 启用后 FastAPI 入口可生成 trace。
- [ ] 启用后 Redis / worker / LLM 路径可建立链路。
- [ ] OTel 不改变当前业务响应。
- [ ] OTel 不替代审计日志。

## Langfuse 脱敏检查

- [ ] Langfuse 为可选能力。
- [ ] 默认不采集原始 message。
- [ ] 默认不采集原始 context。
- [ ] 不采集 secret 明文。
- [ ] 可记录 provider、model、intent、answer_mode、latency、token / cost。
- [ ] 未配置 Langfuse 时主链路零侵入。

## Agent 主链路完整性检查

- [ ] 主链路已按 `rule -> template -> knowledge -> llm -> fallback` 补齐。
- [ ] 规则短路仍为第一优先级。
- [ ] 模板命中可直接返回。
- [ ] 知识库命中路径边界清晰。
- [ ] fallback 仍保留为兜底路径。
- [ ] 主链路结果模式与 schema 保持一致。

## LangGraph 未来演进预留检查

- [ ] `CustomerAgent` 已按 step / pipeline 拆分，而不是持续膨胀为单体 if / else。
- [ ] 模板、知识库、LLM、fallback 有清晰边界。
- [ ] 未来售前流程节点可映射为 graph node。
- [ ] 未来售后流程节点可映射为 graph node。
- [ ] 工具调用边界已预留。
- [ ] 人工审批需求已在文档中定义触发条件。
- [ ] 暂停 / 恢复执行需求已在文档中定义触发条件。
- [ ] 状态持久化需求已在文档中定义触发条件。
- [ ] v0.2.4 未误把 LangGraph 直接引入当前主运行链路。

## 框架引入边界检查

- [ ] `slowapi` 被定义为当前可引入项。
- [ ] OpenTelemetry 被定义为当前可引入项。
- [ ] `prometheus-fastapi-instrumentator` 被定义为当前可引入项。
- [ ] Langfuse 被定义为当前可引入项。
- [ ] `filelock` 或 `portalocker` 被定义为当前可引入项。
- [ ] RQ 被定义为延后评估项。
- [ ] LlamaIndex 被定义为延后评估项。
- [ ] Haystack 被定义为延后评估项。
- [ ] Celery 被定义为延后评估项。
- [ ] LangGraph 被定义为未来售前 / 售后业务流程自动化阶段的预期框架。
- [ ] FastAPI Users 不作为当前主认证系统引入。
- [ ] LangServe 不作为当前主 API 框架替代。

## 测试与文档同步检查

- [ ] 三份 `v0.2.4-framework-hardening-*` 文档已创建。
- [ ] 文档命名符合当前版本规则。
- [ ] 文档内容为中文 UTF-8。
- [ ] 文档无乱码。
- [ ] `learning-code/` 后续实现时需同步。
- [ ] learning-notes 后续实现时需同步。
- [ ] README 后续实现时需同步框架引入边界。
- [ ] `git diff --check` 通过。
