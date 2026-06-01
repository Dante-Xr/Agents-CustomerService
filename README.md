# CustomerService Agent

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-orange.svg)](https://python.langchain.com/)

可插拔的电商独立站智能客服服务。基于 Python、FastAPI 和 LangChain 构建，让不同宿主站只需配置即可获得智能客服能力。

## 项目结构

```
CustomerService/
├── app/                          # uvicorn 入口，兼容 app.main:app
├── src/customer_service/        # 生产代码
│   ├── adapters/                 # 宿主站适配器
│   ├── api/                      # Admin API 和 Chat API
│   ├── core/                     # 核心配置和错误定义
│   ├── knowledge/                # 本地知识库管理
│   ├── llm/                      # 多模型工厂
│   ├── rules/                    # 低 token 规则引擎
│   ├── schemas/                  # Pydantic 数据模型
│   ├── security/                 # 认证和脱敏
│   ├── service/                  # 业务编排
│   ├── templates/                # 回复模板
│   └── main.py                  # FastAPI 应用
├── tests/                        # pytest 测试
├── doc/                          # 项目文档
└── learning-code/                # 学习镜像代码（不参与生产）
```

## 快速开始

### 环境要求

- Python 3.11+

### 安装依赖

```bash
pip install -e .
```

### 配置

```bash
cp .env.example .env
cp config.yaml.example config.yaml
```

编辑 `.env` 配置模型 API key：

```env
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://api.openai.com/v1
```

### 启动服务

```bash
python -m uvicorn src.customer_service.main:app --port 8001 --reload
```

### 健康检查

```bash
curl http://127.0.0.1:8001/health
```

响应：

```json
{
  "service": "customer-service-agent",
  "version": "v0.1.0",
  "status": "ok"
}
```

## 核心模块

### Chat API

```bash
curl -X POST http://127.0.0.1:8001/v1/chat \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": "tenant-a",
    "message": "你好",
    "context": {},
    "locale": "zh-CN"
  }'
```

### 规则引擎 (rules/)

低 token 规则引擎处理高频简单问题，避免不必要的 LLM 调用：

- 问候语
- 感谢语
- 结束对话
- 查订单（缺订单号、未登录）
- 查物流（字段齐全时）
- 商品信息查询

### 知识库 (knowledge/)

服务自身知识库，支持：

- 创建、编辑、发布、归档知识条目
- tenant 隔离
- 关键词检索

### 模板引擎 (templates/)

参数化回复模板，减少 token 消耗：

- `exact_reply`：字段齐全时直接返回
- `guided_reply`：模板生成主内容
- `fallback_reply`：无数据或异常时使用

### 安全模块 (security/)

- `auth`：服务间认证（bearer_token、hmac、jwt）
- `field_policy`：字段 allowlist
- `redaction`：敏感信息脱敏

## 测试

```bash
pytest
ruff check src tests
```

## 非 Docker 本机启动

本项目从 v0.2.1 开始补齐本机 Python + 本机 Redis 的开发启动方式。Docker 是可选部署方式，不是本机开发必需条件。

适用顺序建议：

1. 学习/开发：使用非 Docker 本机启动。
2. 集成验收：使用本机 Redis，或只用 Docker 启动 Redis。
3. 部署演练：使用 Docker Compose。
4. 生产部署：可选择 Linux systemd、Windows 服务、Docker Compose 或云平台。

前置条件：

- Python 3.11+。
- 已执行 `pip install -e .`。
- Redis server 已启动在 `127.0.0.1:6379`。
- `redis-cli` 或兼容 CLI 可用。

启动步骤：

```powershell
copy .env.example .env
copy config.yaml.example config.yaml
.\scripts\dev\check_redis.ps1
.\scripts\dev\start_api.ps1
.\scripts\dev\start_worker.ps1
```

API 生产入口统一为：

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
```

worker 入口统一为：

```powershell
python -m src.customer_service.worker
```

也可以使用一键本机开发脚本：

```powershell
.\scripts\dev\start_local_dev.ps1
```

冒烟测试：

```powershell
.\scripts\dev\smoke_chat.ps1
```

详细说明见 `doc/documents/CustomerService-v0.2.1-local-dev-without-docker.md`。

## Docker 部署

构建镜像：

```bash
docker build -t customer-service-agent:v0.1.0 .
```

运行容器：

```bash
docker run --rm -p 8001:8001 --env-file .env customer-service-agent:v0.1.0
```

使用 compose：

```bash
docker compose -f docker-compose.example.yml up --build
```

## 架构设计

```
商城前台 / 管理后台
        │
        v
宿主站 API 网关（如 SoloSales /api/chat）
        │
        | 鉴权、权限校验、数据脱敏、上下文组装
        v
CustomerService FastAPI 服务
        │
        | 规则引擎 / 模板引擎 / 知识库检索 / LangChain
        v
模型供应商：OpenAI、Gemini、DeepSeek、GLM、MiniMax
```

核心设计是**服务化隔离**。宿主站控制用户身份、订单权限和业务数据；CustomerService 只接收经过脱敏的最小上下文。

## SoloSales 集成

SoloSales 保留 `/api/chat` 作为前端入口，通过 `/api/ai/knowledge/search` 提供只读知识库。

## 许可证

MIT License
