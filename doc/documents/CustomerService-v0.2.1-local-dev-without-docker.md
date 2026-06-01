# CustomerService v0.2.1 非 Docker 本机启动方案

## 目标

本方案用于在不依赖 Docker Desktop 的情况下，使用本机 Python、本机 Redis 和 PowerShell 脚本启动 CustomerService。它适合学习 Python、FastAPI、LangChain、Redis 队列流转，也适合 Docker Desktop 不可用时继续开发。

Docker 是可选部署方式，不是本机开发必需条件。Docker Compose 仍用于环境一致性验证和部署演练，但日常学习与调试可以直接走本机方案。

## 适用场景

- 学习 Python、FastAPI、LangChain、Redis 的基础协作方式。
- 本机调试 API、worker、Redis 队列和任务状态流转。
- Docker Desktop 不可用时继续开发。
- 只想验证业务代码，不想先处理容器环境问题。

## 前置条件

- Python 3.11+。
- 已安装项目依赖：

```powershell
pip install -e .
```

- Redis server 已启动在 `127.0.0.1:6379`。
- `redis-cli` 或兼容 CLI 可用。
- 项目配置使用：

```powershell
$env:CUSTOMER_SERVICE_CONFIG_FILE="config.yaml"
$env:CUSTOMER_SERVICE_REDIS_URL="redis://127.0.0.1:6379/0"
```

## 启动顺序

1. 复制配置：

```powershell
copy .env.example .env
copy config.yaml.example config.yaml
```

2. 检查 Redis：

```powershell
.\scripts\dev\check_redis.ps1
```

3. 启动 API：

```powershell
.\scripts\dev\start_api.ps1
```

API 实际入口为：

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
```

4. 启动 worker：

```powershell
.\scripts\dev\start_worker.ps1
```

worker 实际入口为：

```powershell
python -m src.customer_service.worker
```

5. 冒烟测试：

```powershell
.\scripts\dev\smoke_chat.ps1
```

6. 一键启动 API 和 worker：

```powershell
.\scripts\dev\start_local_dev.ps1
```

该脚本会先运行 Redis 检查。Redis 不通时不会强行启动 worker，避免任务入队后无人消费。

## 常见错误

### redis-cli 找不到

处理方式：安装 Redis、Memurai，或使用兼容 CLI 并保证 `redis-cli` 可被 PowerShell 找到。当前项目脚本也会尝试读取 npm 全局目录中的 `redis-cli.cmd`。

### Redis server 未启动

`check_redis.ps1` 会执行 `redis-cli -h 127.0.0.1 -p 6379 ping`。如果没有返回 `PONG`，需要先启动本机 Redis。

### API 返回 fallback 而不是 queued

可能原因：Redis 不可用、`concurrency.mode` 不是 `redis_queue`、消息被规则或模板直接命中。需要确认 `config.yaml` 中启用了 Redis 队列模式，并发送需要 LLM 的消息。

### worker 无输出或任务不消费

确认 worker 使用同一份 `CUSTOMER_SERVICE_CONFIG_FILE` 和 `CUSTOMER_SERVICE_REDIS_URL`。再检查 Redis 队列 key 是否存在任务。

### PowerShell 执行策略阻止脚本

临时执行可以使用：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev\start_api.ps1
```

## 与 Docker 的关系

- 本机方案用于学习和开发。
- Docker 是可选部署方式，用于环境一致性和部署演练。
- Docker Compose 联动测试只在 Docker daemon 可用时执行。
- 本机方案和 Docker 方案共享同一套 `config.yaml` 与 `.env` 语义。
- 真实 Redis 集成测试仍需要 Redis server 可用，无论 Redis 来自本机安装还是 Docker。

## 调试建议

- API 健康检查：`Invoke-RestMethod http://127.0.0.1:8001/health`。
- 并发指标：`Invoke-RestMethod http://127.0.0.1:8001/v1/metrics/concurrency`。
- Redis ping：`.\scripts\dev\check_redis.ps1`。
- worker 手动启动：`python -m src.customer_service.worker`。
