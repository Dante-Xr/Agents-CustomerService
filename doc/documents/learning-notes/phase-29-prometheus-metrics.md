# Phase 29：Prometheus 指标接入

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M4 - Prometheus 指标接入

## 本阶段目标

本阶段新增标准 `/metrics` 文本端点，用于给 Prometheus 这类监控系统抓取 HTTP 请求指标。

这不是替换 `/v1/metrics/concurrency`。两者职责不同：

- `/metrics`：基础设施监控接口，返回 Prometheus 文本格式，默认关闭。
- `/v1/metrics/concurrency`：业务诊断接口，返回 JSON，需要认证，用于查看队列、LLM 并发和 worker 心跳。

## 本次完成内容

- 在 [config.py](../../../src/customer_service/core/config.py) 中新增 `ObservabilityConfig`。
- 在 [prometheus.py](../../../src/customer_service/observability/prometheus.py) 中新增轻量指标注册表和 middleware。
- 在 [main.py](../../../src/customer_service/main.py) 中按 `observability.prometheus_enabled` 挂载 `/metrics`。
- 在 [config.yaml.example](../../../config.yaml.example) 中新增 `observability` 示例。
- 同步 `learning-code/` 学习镜像。

## 配置示例

```yaml
observability:
  prometheus_enabled: false
```

默认关闭的原因：

- 本机学习阶段不一定需要监控系统；
- 指标端点可能暴露接口路径和状态码分布；
- 生产环境应明确决定是否开放、由谁抓取、是否经过内网或网关限制。

## Python 知识点

本阶段使用 `defaultdict` 保存计数：

```python
self._requests_total: defaultdict[tuple[str, str, str], int] = defaultdict(int)
```

key 是 `(method, path, status_code)`，value 是请求次数。

耗时指标使用 `dataclass` 聚合：

```python
@dataclass
class _DurationBucket:
    count: int = 0
    total_seconds: float = 0.0
```

这样可以输出 Prometheus summary 风格的 `_count` 和 `_sum` 指标。

## FastAPI 知识点

Prometheus middleware 的核心逻辑是：

1. 请求进入时记录 `time.perf_counter()`。
2. 调用 `await call_next(request)` 执行业务路由。
3. 获取响应状态码。
4. 在 `finally` 中记录耗时和状态码。

`finally` 的意义是：即使业务路由抛异常，也尽量记录一次 500 级别的指标，方便排查错误峰值。

## Prometheus 文本格式

接口返回内容类似：

```text
# HELP customer_service_http_requests_total Total HTTP requests.
# TYPE customer_service_http_requests_total counter
customer_service_http_requests_total{method="GET",path="/health",status_code="200"} 1
# HELP customer_service_http_request_duration_seconds HTTP request duration.
# TYPE customer_service_http_request_duration_seconds summary
customer_service_http_request_duration_seconds_count{method="GET",path="/health",status_code="200"} 1
customer_service_http_request_duration_seconds_sum{method="GET",path="/health",status_code="200"} 0.001234
```

Prometheus 抓取时会按指标名和 label 建立时间序列。

## 标签基数风险

当前实现使用真实 `request.url.path` 作为 label。它简单易懂，但生产环境要注意标签基数风险。

例如：

- `/health` 是低基数路径，安全。
- `/v1/tasks/task-a`、`/v1/tasks/task-b` 如果直接进入 label，会产生大量不同路径。

后续优化方向是把真实路径替换为路由模板，例如 `/v1/tasks/{task_id}`，避免 Prometheus 中出现过多时间序列。

## 和成熟框架的关系

v0.2.4 文档中建议评估 `prometheus-fastapi-instrumentator`。本阶段先使用轻量自研实现，原因是：

- 可以用 TDD 快速补齐 `/metrics` 验收点；
- 不增加外部依赖安装门槛；
- 能清楚展示 middleware 和 Prometheus 文本格式的工作原理。

当项目进入更正式的生产部署时，可以把当前模块替换为：

- `prometheus-fastapi-instrumentator`
- `prometheus_client`
- API Gateway / Service Mesh 指标采集

替换时应保持 `/metrics` 端点语义稳定，并继续保留 `/v1/metrics/concurrency` 作为业务诊断接口。

## 调试命令

局部测试：

```powershell
python -m pytest -q tests/test_app_factory.py::test_create_app_mounts_prometheus_metrics_when_enabled
```

启动本机服务后检查：

```powershell
curl http://127.0.0.1:8001/metrics
```

如果返回 404，先确认：

- `config.yaml` 中 `observability.prometheus_enabled` 是否为 `true`；
- API 是否使用了正确的 `CUSTOMER_SERVICE_CONFIG_FILE`；
- 服务是否在修改配置后重启。

## 常见错误

1. `/metrics` 返回 404。
   - 默认关闭，需要显式启用 `observability.prometheus_enabled`。

2. `/metrics` 有 HELP/TYPE 但没有请求指标。
   - 先访问 `/health` 或 `/v1/chat`，再访问 `/metrics`。

3. Prometheus 抓取失败。
   - 检查端口、防火墙、服务监听地址和 Prometheus scrape 配置。

4. 指标数量快速膨胀。
   - 检查 path label 是否包含 task_id、order_id 等高基数字段。
   - 后续应改为路由模板路径。
