# CustomerService v0.2.4 Framework Hardening 规格说明

版本：v0.2.4  
规格日期：2026-06-12  
关联来源：`CustomerService 成熟框架引入与重构优化计划`  
前置版本：[v0.2.3 管理配置页与问答测试台规格说明](./v0.2.3-admin-config-console-spec.md)

## 目标

v0.2.4 的目标不是推倒重来，而是在当前 CustomerService 结构上补齐安全、可靠性、可观测性和主链路完整性，并为未来复杂业务流程阶段预留成熟框架引入路径。

当前项目的主定位仍是问答型智能客服服务。v0.2.4 要做的是把它从“功能可用”推进到“更稳、更安全、更可观测、更易演进”的状态。

## 当前状态

当前项目主要结构为：

- FastAPI 单体服务。
- 自研 Redis queue / worker。
- 规则短路优先。
- `CustomerAgent` 仍是薄编排。
- 模板、知识库、宿主知识库适配器已经存在。
- Admin 配置控制台、任务查询、运行指标和健康检查已具备基础能力。

当前更大的工程问题不在 LangChain 编排能力本身，而在：

- Redis 队列与并发令牌的可靠性边界。
- HMAC 和 tenant 隔离的安全边界。
- 观测能力缺口。
- 模板与知识库尚未完全接入默认客服主链路。

## 版本目标

v0.2.4 聚焦以下四件事：

1. 修复当前主链路中的可靠性和一致性硬缺口。
2. 增强认证、防重放、限流、审计和配置保存安全。
3. 增加标准可观测能力，不替代现有业务诊断接口。
4. 把 `CustomerAgent` 从薄问答编排演进为可迁移的阶段式流水线。

## 范围内

- Redis LLM 并发限制原子化。
- processing queue 恢复机制。
- rejected / retry / dead letter 状态一致性修复。
- HMAC 时间窗和防重放增强。
- tenant 绑定增强。
- 请求级限流。
- Prometheus `/metrics`。
- OpenTelemetry trace。
- Langfuse 可选 LLM tracing。
- 配置写锁和审计增强。
- `CustomerAgent` 主链路补齐为 `rule -> template -> knowledge -> llm -> fallback`。
- 为未来 LangGraph、RQ、RAG adapter 定义迁移边界。

## 范围外

- 不在 v0.2.4 中整体迁移 Celery / RQ。
- 不在 v0.2.4 中整体改写为 LangGraph。
- 不在 v0.2.4 中引入 FastAPI Users 作为主认证系统。
- 不在 v0.2.4 中用 LangServe 替代当前 FastAPI API。
- 不在 v0.2.4 中落地完整 RAG 向量检索平台。

## 框架引入结论

### 立即可引入

- `slowapi`
- OpenTelemetry
- `prometheus-fastapi-instrumentator`
- Langfuse
- `filelock` 或 `portalocker`

这些库的共同特点是：

- 引入范围小。
- 与现有主链路兼容。
- 不要求重写现有 API 合约。
- 可作为默认关闭或可选启用能力接入。

### 延后评估

- RQ
- LlamaIndex
- Haystack
- Celery

这些能力更适合作为后续阶段的 adapter 或替换候选，而不是当前默认主链路的一部分。

### 未来明确预期引入

- LangGraph

LangGraph 在 v0.2.4 中不直接进入默认运行链路，但要明确它的未来定位：

- 当客服逻辑仍以“问答”为主时，不需要用 LangGraph 重写 `CustomerAgent`。
- 当客服能力升级为“售前/售后业务流程自动化”时，LangGraph 成为优先候选框架。

## LangGraph 未来引入预期

### 当前不引入的原因

- 当前主链路仍以单轮问答和规则短路为主。
- 复杂度主要在队列可靠性、安全和可观测性，而不是 agent graph 编排。
- 过早 graph 化会增加学习成本、测试复杂度和状态治理成本。

### 进入候选的业务触发条件

当出现以下场景时，应进入 LangGraph 评估阶段：

- 售前流程：
  - 商品推荐
  - 库存确认
  - 优惠策略判断
  - 线索收集
  - 转销售
- 售后流程：
  - 退款申请
  - 订单修改
  - 物流异常处理
  - 工单流转
  - 人工审批
- 多步工具链：
  - 订单查询
  - CRM / ERP 接口调用
  - 优惠券发放
  - 人工回填
  - 状态恢复
- 人工介入：
  - human-in-the-loop
  - 审批节点
  - 暂停 / 恢复执行

### LangGraph 未来职责

LangGraph 在未来阶段的职责应限定为：

- 多步骤流程编排。
- 节点级状态持久化。
- 中断恢复。
- 人工审批与回退。
- 多工具调用链路管理。

LangGraph 不应用来替代：

- 当前 FastAPI API 框架。
- 当前 Admin 配置管理职责。
- 当前基础认证、限流和审计边界。

## 关键规格

### 队列可靠性

要求：

- Redis LLM 并发获取与释放必须原子化。
- processing queue 必须支持崩溃恢复。
- rejected、retried、dead-lettered 任务状态必须一致。
- 不允许出现“任务已保存但未成功入队且状态不可解释”的状态。

### 安全增强

要求：

- HMAC 增加时间窗校验。
- HMAC 增加 nonce 或签名摘要防重放。
- tenant 不能再只信任请求体。
- 管理 API 和公开聊天 API 增加请求级限流。
- 配置写入增加文件级互斥锁。
- 审计日志增加 request_id、tenant_id、task_id、config hash 等基础字段。

### 可观测性

要求：

- 新增标准 `/metrics` 端点。
- `/v1/metrics/concurrency` 保持业务诊断接口定位，不与 `/metrics` 合并。
- OpenTelemetry 用于 trace API、Redis、worker 和 LLM 调用链路。
- Langfuse 用于可选 LLM tracing，但默认必须脱敏，不采集 secret 明文。

### Agent 主链路

要求：

- 默认问答主链路演进为：
  - `rule -> template -> knowledge -> llm -> fallback`
- 规则短路仍是第一优先级。
- 模板命中时优先返回模板答案。
- 知识库命中时支持知识型回答或为 LLM 生成补充上下文。
- fallback 仍作为慢路径失败和降级兜底。

### LangGraph 未来演进接口

v0.2.4 只要求预埋迁移边界，不要求 graph 化：

- 定义可迁移的 `AgentContext` 或等价上下文结构。
- 定义 step result 或等价阶段结果结构。
- 明确 tool invocation 边界。
- 预留人工审批节点语义。
- 预留状态恢复点语义。

验收标准是“未来可迁移”，不是“本阶段已迁移”。

## 公共接口变化

v0.2.4 允许新增以下公共能力：

- 标准 `/metrics` 端点。
- 配置模型中的 observability、rate limit、anti-replay 等区块或开关。

以下接口边界必须保持：

- `/v1/chat` 继续作为主对话入口。
- `/v1/tasks/{task_id}` 继续作为任务查询入口。
- `/v1/metrics/concurrency` 继续作为业务诊断接口。

## 非目标

- 不在本阶段把 `CustomerAgent` 整体改写成 LangGraph runtime。
- 不在本阶段把自研队列直接替换成 Celery 或 RQ。
- 不在本阶段引入完整用户注册、登录、密码重置和 OAuth 用户生命周期系统。
- 不在本阶段把知识库整体改写成 LlamaIndex 或 Haystack 平台。

## 验收原则

v0.2.4 的核心验收标准是：

- 当前问答型客服主链路更稳定。
- 当前安全边界更明确。
- 当前运维观测更标准。
- 后续复杂业务流程引入 LangGraph 时，不需要推倒重来。
