# CustomerService Agent

CustomerService Agent 是一个面向电商独立站的可插拔智能客服服务。

v0.1.0 阶段 1 先提供 Python + FastAPI 项目脚手架、健康检查接口、示例配置和测试入口。

## 本地启动

```bash
uvicorn app.main:app --port 8001
```

## 健康检查

```bash
curl http://127.0.0.1:8001/health
```

期望响应：

```json
{
  "service": "customer-service-agent",
  "version": "v0.1.0",
  "status": "ok"
}
```

## 测试

```bash
pytest
ruff check src tests
```

`learning-code/` 是学习镜像代码，不参与生产运行、测试和 Docker 打包。
