# CustomerService 学习记录索引

## 阅读方式

建议按阶段顺序阅读学习记录。每个阶段对应一次功能建设或质量验收，重点记录"做了什么、为什么这样做、如何调试"。

## 阶段索引

1. `phase-01-project-scaffold.md`：项目脚手架、Python 包结构、FastAPI 最小服务。
2. `phase-02-config-system.md`：配置系统、环境变量、YAML 配置读取。
3. `phase-03-llm-factory.md`：LangChain 多模型工厂、Fake LLM、provider 抽象。
4. `phase-04-security-redaction.md`：认证、HMAC、敏感信息脱敏、字段策略。
5. `phase-05-local-knowledge.md`：服务自身知识库、tenant 隔离、关键词检索。
6. `phase-06-host-knowledge-adapter.md`：宿主站知识库 Adapter、HTTP 契约、降级策略。
7. `phase-07-reply-templates.md`：回复模板、字段校验、模板渲染。
8. `phase-08-low-token-rules.md`：低 token 规则引擎、高频客服问题直答。
9. `phase-09-chat-api.md`：Chat API、Agent 编排、fallback。
10. `phase-10-solosales-integration.md`：SoloSales 接入、安全代理、宿主站上下文。
11. `phase-11-docker-packaging.md`：Dockerfile、Compose、容器启动说明。
12. `phase-12-test-acceptance.md`：pytest、ruff、健康检查、Docker 环境检查。
13. `phase-13-gap-explanation.md`：编号缺口说明、阅读衔接。
14. `phase-14-high-concurrency-architecture.md`：高并发架构、Redis 队列、worker、限流器。
15. `phase-15-real-redis-integration.md`：真实 Redis 集成、RedisClient、健康检查。
16. `phase-16-api-authentication.md`：**v0.2.2 新增** — API 认证基线、FastAPI Depends、Bearer Token。
17. `phase-17-security-context.md`：**v0.2.2 新增** — SecurityContext、多租户认证边界、tenant 绑定。
18. `phase-18-idempotency-key-hash.md`：**v0.2.2 新增** — 幂等键 SHA-256 hash 化、PII 防护。
19. `phase-19-redis-atomicity.md`：**v0.2.2 新增** — Redis Lua 脚本原子入队、并发安全。
20. `phase-20-health-checks.md`：**v0.2.2 新增** — /live 与 /ready 健康检查拆分。
21. `phase-21-worker-reliable-consumption.md`：**v0.2.2 新增** — Worker 可靠消费、processing queue、retry、DLQ。
22. `phase-22-request-lifecycle.md`：**文档整改新增** — 请求生命周期总览、API 到 worker 的完整主线。
23. `phase-23-redis-key-and-state-machine.md`：**文档整改新增** — Redis key 语义、任务状态机、幂等和并发令牌。
24. `phase-24-test-map.md`：**文档整改新增** — 测试地图、单测 / 集成 / 验收的区别。
25. `phase-25-admin-config-and-chat-console.md`：**v0.2.3 新增** — 管理配置页、Admin 认证、宿主站接入模式、配置保存和问答测试台。
26. `phase-26-framework-hardening-redis-atomic-limiter.md`：**v0.2.4 新增** — Redis LLM 原子限流、processing 恢复、Lua 脚本、TDD 红绿验证。
27. `phase-27-hmac-anti-replay-and-tenant-binding.md`：**v0.2.4 新增** — HMAC 时间窗、防重放、tenant 绑定增强。
28. `phase-28-request-rate-limit.md`：**v0.2.4 新增** — 请求级限流、HTTP 429、与 LLM 并发限流的区别。
29. `phase-29-prometheus-metrics.md`：**v0.2.4 新增** — Prometheus `/metrics`、HTTP 指标、与业务诊断 metrics 的区别。
30. `phase-30-trace-context.md`：**v0.2.4 新增** — Trace 上下文、traceparent、OpenTelemetry 后续接入边界。
31. `phase-31-llm-tracing-langfuse-boundary.md`：**v0.2.4 新增** — LLM tracing、Langfuse 预留接口、脱敏写入边界。
32. `phase-32-agent-pipeline-langgraph-boundary.md`：**v0.2.4 新增** — Agent 显式 pipeline、step 边界、未来 LangGraph 节点映射。
33. `phase-33-config-lock-and-audit.md`：**v0.2.4 新增** — 配置写锁、原子写、审计字段和 config hash。
34. `phase-34-queue-port-rq-placeholder.md`：**v0.2.4 新增** — 队列 port、RQ adapter 预留、默认 Redis queue 边界。
35. `phase-35-langgraph-future-contracts.md`：**v0.2.4 新增** — LangGraph 未来接口、工具调用、人工审批和状态恢复边界。
36. `phase-36-rag-retrieval-adapter.md`：**v0.2.4 新增** — RAG retrieval adapter、统一检索结果、LlamaIndex/Haystack 预留。
37. `learning-note-template.md`：**文档整改新增** — 阶段学习记录统一模板。
38. `naming-and-terms.md`：**文档整改新增** — 术语与命名约定，统一宿主站、tenant、worker、LLM、Redis 的写法。

> 说明：当前索引中还没有单独的 `phase-13` 文档，这是本轮文档整改的待补项之一。阅读时可以先按 `phase-12 -> phase-14` 继续，不影响理解主线演进。

## 每篇学习记录应包含什么

每篇学习记录建议包含：本阶段目标、本次完成内容、涉及文件、Python 知识点、FastAPI 或 LangChain 知识点、调试命令、常见错误、排查思路和验收结果。

## 术语约定

建议先读 [naming-and-terms.md](./naming-and-terms.md)，再阅读各阶段文档。这样能统一理解宿主站、租户、worker、LLM、LangChain 和 Redis 的写法。

## 常用调试命令

```bash
python -m ruff check src tests
python -m pytest -q
python -m pytest -q tests/test_chat_api.py
python -m uvicorn src.customer_service.main:app --port 8001
```

健康检查：`curl http://127.0.0.1:8001/health`、`/live`、`/ready`。

Docker 环境检查：

```bash
docker --version
docker compose version
```

## 学习代码与运行代码的关系

运行版代码位于 `src/customer_service/`，学习镜像代码位于 `learning-code/customer_service/`。二者应保持同路径、同函数、同行为，但只有 `src/` 参与测试、Docker 和生产部署。

## 后续维护规则

后续每新增一个开发阶段，都需要同步完成：更新 `src/` 运行版源码；如有行为变化，同步更新 `learning-code/` 学习镜像；新增或更新本目录下对应阶段学习记录；运行 `python -m pytest -q` 和 `python -m ruff check src tests`。
