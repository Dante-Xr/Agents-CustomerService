# Phase 31：LLM Tracing 与 Langfuse 预留边界

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M6 - Langfuse 可选 LLM tracing

## 本阶段目标

本阶段为 LLM 调用增加“可选追踪 hook”，用于记录脱敏后的模型调用元数据，并为未来接入 Langfuse 预留稳定接口。

本阶段不连接真实 Langfuse 服务，不发送网络请求，也不保存原始 `message` / `context`。

## 本次完成内容

- 新增 [llm_tracing.py](../../../src/customer_service/service/llm_tracing.py)。
- 在 [customer_agent.py](../../../src/customer_service/service/customer_agent.py) 中支持注入 `llm_trace_sink`。
- 在 [config.py](../../../src/customer_service/core/config.py) 中为 `ObservabilityConfig` 新增 Langfuse 开关和环境变量名。
- 在 [config.yaml.example](../../../config.yaml.example) 中新增 Langfuse 配置示例。
- 新增测试，确认 trace event 不包含原始邮箱、手机号和密码。
- 同步 `learning-code/` 学习镜像。

## 配置示例

```yaml
observability:
  prometheus_enabled: false
  trace_enabled: false
  langfuse_enabled: false
  langfuse_public_key_env: LANGFUSE_PUBLIC_KEY
  langfuse_secret_key_env: LANGFUSE_SECRET_KEY
```

Langfuse 默认关闭。真实密钥仍应放在 `.env` 或系统环境变量中，不写入 `config.yaml`。

## 设计边界

本阶段新增的核心接口是 `LLMTraceSink`：

```python
class LLMTraceSink(Protocol):
    def record(self, event: LLMTraceEvent) -> None:
        ...
```

`CustomerAgent` 只依赖这个协议，不直接依赖 Langfuse SDK。

这样做的好处：

- 测试可以使用 `InMemoryLLMTraceSink`。
- 本机调试可以把事件写到日志或内存。
- 生产环境可以新增 `LangfuseLLMTraceSink`。
- 如果以后换成其他 LLM tracing 平台，Agent 主逻辑不需要重写。

## 脱敏原则

LLM tracing 平台通常会保存 prompt、completion、metadata 和耗时。如果直接上传原始消息，可能包含：

- 邮箱。
- 手机号。
- 地址。
- 订单号。
- 支付流水。
- API key。
- 用户 token。

因此本阶段只记录：

- `tenant_id`
- `provider`
- `model`
- `answer_mode`
- `intent`
- `latency_ms`
- `message_preview`
- `context_preview`
- `token_count`
- `cost`

其中 `message_preview` 和 `context_preview` 已经经过脱敏处理。

## Python 知识点

本阶段使用 `Protocol` 做接口抽象：

```python
class LLMTraceSink(Protocol):
    def record(self, event: LLMTraceEvent) -> None:
        ...
```

`Protocol` 的重点是“结构化类型”：只要一个对象有 `record(event)` 方法，就可以当作 `LLMTraceSink` 使用。

这比让 `CustomerAgent` 直接依赖某个具体 Langfuse 类更灵活。

## Agent 调用流程

当前 LLM 调用链路：

1. `CustomerAgent.chat()` 先执行规则路由。
2. 规则命中时直接返回，不写 LLM trace。
3. 只有 `RuleIntent.LLM_REQUIRED` 时才调用模型。
4. LLM 成功时记录 `answer_mode=llm`。
5. LLM 超时时记录 `answer_mode=fallback`。
6. 未配置 `llm_trace_sink` 时不记录任何事件。

## 调试命令

局部测试：

```powershell
python -m pytest -q tests/test_chat_api.py::test_llm_tracing_records_metadata_without_raw_sensitive_payload
```

全量验证：

```powershell
python -m pytest -q
python -m ruff check src tests
git diff --check
```

## 常见错误

1. trace event 没有产生。
   - 检查 Agent 是否注入了 `llm_trace_sink`。
   - 检查消息是否真的进入 LLM 分支，规则直答不会写 LLM trace。

2. trace event 中出现敏感原文。
   - 检查 `redact_sensitive_text()` 是否覆盖该类型文本。
   - 检查 context key 是否应加入敏感 key 集合。

3. 以为已经接入真实 Langfuse。
   - 本阶段只是 hook 和脱敏边界。
   - 真实 Langfuse SDK 写入器应在后续实现，并继续复用 `LLMTraceSink`。

## 后续演进

后续接入真实 Langfuse 时建议新增：

- `LangfuseLLMTraceSink`。
- Langfuse SDK 初始化工厂。
- 采样率配置。
- trace_id 关联。
- token/cost 统计。
- 失败重试或降级策略。

关键原则不变：任何写入第三方观测平台的数据，都必须先经过脱敏和字段审查。
