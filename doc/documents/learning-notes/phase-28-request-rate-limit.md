# Phase 28：请求级限流

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M3 - 请求级限流接入

## 本阶段目标

本阶段给 CustomerService 增加一层 HTTP 请求级限流能力。它用于在请求进入业务路由前拦截过高频率的访问，避免 `/v1/chat`、`/v1/admin/config`、`/v1/tasks/` 这类接口被单个来源持续压测或误调用。

本阶段只实现轻量进程内限流，作为 v0.2.4 工程加固的最小可运行版本。后续如果进入多进程、多实例或公网生产部署，应优先评估 Redis/slowapi/API Gateway 级限流。

## 本次完成内容

- 在 [config.py](../../../src/customer_service/core/config.py) 中新增 `RateLimitConfig`。
- 在 [main.py](../../../src/customer_service/main.py) 中按配置挂载 `InMemoryRateLimitMiddleware`。
- 新增 [rate_limit.py](../../../src/customer_service/security/rate_limit.py)，实现固定窗口请求计数和 HTTP 429 响应。
- 为 `/v1/chat` 和 `/v1/admin/config` 增加限流测试。
- 同步 `learning-code/` 学习镜像，补充详细中文注释。

## 配置结构

```yaml
rate_limit:
  enabled: true
  max_requests: 60
  window_seconds: 60
  protected_path_prefixes:
    - /v1/chat
    - /v1/admin/
    - /v1/tasks/
```

字段含义：

- `enabled`：是否启用请求级限流。
- `max_requests`：每个窗口允许通过的最大请求数。
- `window_seconds`：固定窗口长度，单位为秒。
- `protected_path_prefixes`：需要限流的路径前缀。

## Python 知识点

本阶段使用了 `dataclass` 保存简单计数桶：

```python
@dataclass
class _RateBucket:
    window_started_at: float
    count: int
```

`dataclass` 适合这种只有数据、没有复杂行为的小对象。它会自动生成初始化函数，让代码比手写 `__init__` 更简洁。

限流计数保存在字典中：

```python
self._buckets: dict[str, _RateBucket] = {}
```

key 由客户端地址、tenant 和路径组成。这样可以避免一个租户的 `/v1/chat` 请求影响另一个租户，也能让管理接口和聊天接口分开计数。

## FastAPI 知识点

FastAPI 基于 Starlette middleware 机制。请求进入具体路由函数前，会先经过 middleware 的 `dispatch()`。

如果 middleware 返回：

```python
return await call_next(request)
```

表示继续执行后续路由。

如果 middleware 直接返回：

```python
return JSONResponse(status_code=429, content={"detail": "Too many requests"})
```

后续路由不会执行，请求会被立即拒绝。

## 和 LLM 并发限流的区别

请求级限流和 LLM 并发限流不是同一层能力。

请求级限流：

- 发生在 HTTP 入口。
- 目标是限制请求频率。
- 过量请求返回 `429 Too Many Requests`。
- 当前实现是进程内计数。

LLM 并发限流：

- 发生在任务执行和模型调用阶段。
- 目标是限制同时调用 LLM 的任务数量。
- 依赖 Redis token/semaphore 语义。
- 用于保护模型额度、成本和下游响应稳定性。

两者应该同时存在：前者挡住过量入口流量，后者控制真正昂贵的模型执行资源。

## TDD 红绿过程

本阶段先写失败测试：

- `test_create_app_rate_limits_chat_requests_when_enabled`
- `test_admin_config_api_can_be_rate_limited`

初始失败原因是 `RateLimitConfig` 不存在，说明配置模型还没有支持限流。

随后最小实现：

1. 增加 `RateLimitConfig`。
2. 在 `AppConfig` 和 `load_config()` 中接入 `rate_limit`。
3. 新增 `InMemoryRateLimitMiddleware`。
4. 在 `create_app()` 中根据配置挂载 middleware。

最后重新运行对应测试，确认超过阈值时返回 429。

## 调试命令

局部测试：

```powershell
python -m pytest -q tests/test_app_factory.py::test_create_app_rate_limits_chat_requests_when_enabled
python -m pytest -q tests/test_admin_config_console.py::test_admin_config_api_can_be_rate_limited
```

全量测试：

```powershell
python -m pytest -q
python -m ruff check src tests
git diff --check
```

## 常见错误

1. 没有返回 429。
   - 检查 `rate_limit.enabled` 是否为 `true`。
   - 检查 `protected_path_prefixes` 是否匹配当前路径。
   - 检查每次请求是否使用了不同 tenant 或不同路径。

2. 管理接口没有被限流。
   - 默认前缀是 `/v1/admin/`，可以覆盖 `/v1/admin/config`。
   - 如果请求路径不带尾部斜杠，应确认配置中是否需要额外加入 `/v1/admin`。

3. 多进程下限流效果不一致。
   - 当前实现是进程内字典，不跨进程共享。
   - 多进程、多节点应使用 Redis/slowapi/API Gateway 方案。

4. 反向代理后来源 IP 不准确。
   - `request.client.host` 可能是代理地址。
   - 生产环境应在可信代理边界统一处理真实客户端 IP，不要直接信任用户传入的 `X-Forwarded-For`。

## 后续演进

v0.2.4 文档建议后续评估 `slowapi`。当前阶段先保留一个清晰、可测试的本地实现，原因是：

- 能快速补齐请求入口保护；
- 不要求 Redis 或额外中间件即可运行测试；
- 后续替换为 Redis/slowapi 时，仍可沿用 `RateLimitConfig` 和挂载边界。

当项目进入公网部署、多进程 worker 或多租户生产场景时，应把限流状态迁移到 Redis 或 API Gateway，避免每个进程独立计数导致全局限流失真。
