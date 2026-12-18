# CustomerService Agent

面向电商独立站的可插拔智能客服后端原型，基于 Python、FastAPI、Redis 队列和 Worker 构建。宿主站负责身份、订单权限与业务真相；本服务负责对话编排、队列、模板、知识检索和 LLM 调用边界。

## 文档

完整技术文档已迁移至 [docs/README.md](docs/README.md)：

- [当前规格](docs/specs/current.md)：当前代码已支持的行为与证据。
- [本地开发](docs/how-to/local-development.md) 与 [配置参考](docs/reference/configuration.md)。
- [架构概览](docs/architecture/overview.md) 与 [运行链路](docs/architecture/runtime.md)。
- [版本路线图](docs/releases/roadmap.md) 与 [未来变更](docs/changes/README.md)。
- [旧文档迁移记录](docs/legacy/README.md)：保留原 `doc/` 内容及 SHA-256 追溯。

## 快速开始

```powershell
pip install -e .
pip install -e .[dev]
copy config.yaml.example config.yaml
copy .env.example .env
```

设置 `CUSTOMER_SERVICE_API_TOKEN` 与 `CUSTOMER_SERVICE_HMAC_SECRET` 后启动：

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
```

最小默认 app 的 service token 是 `local-dev-token`。使用 Redis 队列或完整 YAML 配置时，请遵循 [本地开发指南](docs/how-to/local-development.md)。

### 本机 Python（开发推荐）

使用正式配置、Redis 队列和实际 LLM 时，请启动配置驱动的生产入口：

```powershell
python -m uvicorn src.customer_service.production:app --host 127.0.0.1 --port 8001 --reload
```

### Docker

生产 Compose 不会公开 Redis 端口，且要求在 `.env` 中设置 `REDIS_PASSWORD`、
每租户 token 和管理 token：

```powershell
docker build -t customer-service-agent .
docker compose -f docker-compose.example.yml up
```

## 验证

```powershell
pytest -q
python -m ruff check .
```

当前版本标识存在差异：包版本为 `0.1.0`，运行时服务版本为 `v0.2.2`，代码功能阶段为 v0.2.4（未打 tag）。详见 [发布清单](docs/releases/manifest.json)。
