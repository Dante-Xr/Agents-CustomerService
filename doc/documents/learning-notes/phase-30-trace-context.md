# Phase 30：Trace 上下文与 OpenTelemetry 预留

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M5 - OpenTelemetry trace 接入

## 本阶段目标

本阶段为 CustomerService 增加基础 trace 上下文能力：请求进入 FastAPI 后，可以生成或复用 `trace_id`，并通过响应头返回给调用方。

这一步不是完整 OpenTelemetry collector/exporter 接入，而是先补齐可传播 trace 边界，为后续 API、Redis、worker、LLM 调用链路串联打基础。

## 本次完成内容

- 在 [config.py](../../../src/customer_service/core/config.py) 中为 `ObservabilityConfig` 新增 `trace_enabled`。
- 新增 [tracing.py](../../../src/customer_service/observability/tracing.py)，实现 `TraceContextMiddleware`。
- 在 [main.py](../../../src/customer_service/main.py) 中按配置挂载 trace middleware。
- 在 [config.yaml.example](../../../config.yaml.example) 中新增 `observability.trace_enabled` 示例。
- 同步 `learning-code/` 学习镜像。

## 配置示例

```yaml
observability:
  prometheus_enabled: false
  trace_enabled: false
```

默认关闭是为了保持现有 HTTP 响应不变。需要调试跨服务链路时，再显式开启。

## W3C traceparent 基础

`traceparent` 是标准 trace 传播 header，常见格式：

```text
00-0123456789abcdef0123456789abcdef-0123456789abcdef-01
```

字段含义：

- `00`：版本号。
- `0123456789abcdef0123456789abcdef`：32 位 trace_id，表示一次完整链路。
- `0123456789abcdef`：16 位 span_id，表示链路中的一个执行片段。
- `01`：flags，常用于采样标记。

本阶段的策略：

- 如果上游请求带合法 `traceparent`，复用其中的 `trace_id`。
- 如果没有合法 `traceparent`，生成新的 32 位十六进制 `trace_id`。
- 每次请求生成新的 `span_id`。
- 响应头返回 `X-Trace-Id` 和新的 `traceparent`。

## FastAPI 知识点

`TraceContextMiddleware` 使用 middleware 包裹请求：

```python
response = await call_next(request)
response.headers["X-Trace-Id"] = trace_id
response.headers["traceparent"] = traceparent
```

同时把 trace 信息放到：

```python
request.state.trace_id = trace_id
request.state.traceparent = traceparent
```

`request.state` 是 FastAPI/Starlette 提供的请求级临时存储。后续如果审计日志、业务日志或工具调用需要 trace_id，可以从这里读取。

## 和 OpenTelemetry 的关系

完整 OpenTelemetry 通常包含：

- instrumentation：自动或手动采集 span。
- context propagation：跨服务传播 trace 上下文。
- exporter：把 trace 发送到 collector 或观测平台。
- collector：接收、处理、转发 trace。

本阶段只完成最轻量的 context propagation。这样做的原因：

- 不要求本机安装 collector；
- 不引入外部服务依赖；
- 先让 API 响应和日志具备基础关联 id；
- 后续接入官方 OpenTelemetry SDK 时可以平滑替换 middleware。

## 调试命令

局部测试：

```powershell
python -m pytest -q tests/test_app_factory.py::test_create_app_adds_trace_headers_when_enabled
python -m pytest -q tests/test_app_factory.py::test_create_app_reuses_incoming_traceparent_when_trace_enabled
```

本机 curl 调试：

```powershell
curl -i http://127.0.0.1:8001/health
curl -i -H "traceparent: 00-0123456789abcdef0123456789abcdef-0123456789abcdef-01" http://127.0.0.1:8001/health
```

预期响应头包含：

```text
X-Trace-Id: 0123456789abcdef0123456789abcdef
traceparent: 00-0123456789abcdef0123456789abcdef-<新的span_id>-01
```

## 常见错误

1. 响应头没有 `X-Trace-Id`。
   - 检查 `observability.trace_enabled` 是否为 `true`。
   - 修改配置后需要重启 API。

2. 上游传入的 trace_id 没有复用。
   - 检查 `traceparent` 是否为 `00-32位trace_id-16位span_id-2位flags`。
   - trace_id 和 span_id 不能是全 0。
   - 当前校验要求十六进制小写字符。

3. 以为已经完成完整 OTel。
   - 本阶段只是上下文传播预留，不包含 exporter、collector、span 树和外部观测平台。

## 后续演进

后续可以在这个基础上接入：

- OpenTelemetry FastAPI instrumentation。
- Redis client instrumentation。
- worker 任务执行 span。
- LLM 调用 span。
- Langfuse 或其他 LLM tracing 平台。

当这些能力接入后，`trace_id` 应贯穿 API、任务入队、worker 执行、知识库查询和 LLM 调用，方便定位一次客服请求的完整耗时与失败点。
