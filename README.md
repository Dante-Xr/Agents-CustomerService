# CustomerService Agent

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-orange.svg)](https://python.langchain.com/)

可插拔的电商独立站智能客服服务。基于 Python、FastAPI 和 LangChain 构建，让不同宿主站只需配置即可获得智能客服能力。

## 项目结构

```text
CustomerService/
├── app/                    # uvicorn app.main:app 入口
├── src/customer_service/   # 生产代码
├── learning-code/          # 学习镜像代码
├── tests/                  # pytest 测试
├── doc/                    # 项目文档
├── Dockerfile              # Docker 镜像
├── docker-compose.example.yml
```

## 快速开始

环境准备：

```bash
cp .env.example .env
cp config.yaml.example config.yaml
```

安装依赖并启动：

```bash
python -m pip install -e .[dev]
uvicorn app.main:app --port 8001
```

健康检查：

```bash
curl http://127.0.0.1:8001/health
```

## Chat API

```bash
curl -X POST http://127.0.0.1:8001/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"tenant_id":"tenant-a","message":"你好","context":{},"locale":"zh-CN"}'
```

## Docker 部署

构建镜像：

```bash
docker build -t customer-service-agent:v0.1.0 .
```

运行容器：

```bash
docker run --rm -p 8001:8001 --env-file .env customer-service-agent:v0.1.0
```

使用 compose 部署：

```bash
docker compose -f docker-compose.example.yml up
```

## 测试

```bash
python -m pytest -q
ruff check src tests
```

## 核心能力

- `src/` 生产代码
- `learning-code/` 学习镜像代码，不参与 Docker 构建
- 多模型接入：OpenAI、Gemini、DeepSeek、GLM、MiniMax
- 可插拔 Adapter：mock、http、solosales

## SoloSales 集成

SoloSales 保留 `/api/chat` 调用 Python CustomerService `/v1/chat`，并通过 `/api/ai/knowledge/search` 提供只读知识库。

## 许可证

MIT License
