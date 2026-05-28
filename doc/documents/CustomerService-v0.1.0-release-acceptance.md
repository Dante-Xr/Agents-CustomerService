# CustomerService v0.1.0 发布验收说明

## 发布范围

v0.1.0 已完成一个可插拔的 Python + LangChain 智能客服服务首版，包括配置系统、多模型工厂、安全脱敏、本地知识库、宿主站知识库 Adapter、回复模板、低 token 规则、Chat API、SoloSales 接入、Docker 打包配置、测试验收和学习文档体系。

## 已完成能力

- 独立 FastAPI 服务入口：`src.customer_service.main:app`。
- 标准健康检查接口：`GET /health`。
- 标准聊天接口：`POST /v1/chat`。
- 多模型配置工厂，支持 OpenAI、Gemini、DeepSeek、GLM、MiniMax 的扩展路径。
- 服务自身知识库管理和检索。
- 宿主站知识库只读 Adapter，包含 SoloSales 兼容契约。
- 通用回复模板和字段安全校验。
- 高频问题低 token 规则回复。
- Bearer token、HMAC、敏感信息脱敏和字段策略。
- Dockerfile、docker-compose 示例和 Docker 静态配置测试。
- 运行版代码、学习镜像代码、学习笔记和项目结构说明。

## 验收命令

```bash
python -m ruff check src tests
python -m pytest -q
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001
```

健康检查结果：

```json
{"service":"customer-service-agent","version":"v0.1.0","status":"ok"}
```

## 当前测试结果

阶段 12 验收时已确认：

- `python -m ruff check src tests`：通过。
- `python -m pytest -q`：53 个测试通过。
- FastAPI `/health`：返回 `ok`。

## Docker 状态

当前已通过 winget 安装 Docker CLI（Docker.DockerCLI 29.5.2），但 Docker daemon 没有运行。Docker Desktop 自动安装在当前会话中超时，因此真实 Docker build/run 尚未通过。

已完成的 Docker 相关内容：

- `Dockerfile` 已创建。
- `.dockerignore` 已创建。
- `docker-compose.example.yml` 已创建。
- `tests/test_docker_packaging.py` 已覆盖 Docker 配置静态检查。

后续在安装 Docker Desktop 后，需要补充执行：

```bash
docker build -t customer-service-agent:v0.1.0 .
docker run --rm -p 8001:8001 --env-file .env customer-service-agent:v0.1.0
```

Docker CLI 实际验证：

```text
Docker version 29.5.2, build 79eb04c
failed to connect to the docker API at npipe:////./pipe/docker_engine
```

## 发布边界

生产运行只应依赖：

- `src/`
- `pyproject.toml`
- `.env.example`
- `config.yaml.example`
- `Dockerfile`
- `docker-compose.example.yml`

`learning-code/`、`doc/` 和 `tests/` 用于学习、文档和验证，不作为生产运行依赖。

## 后续建议

v0.1.0 可作为首个可演示版本。下一阶段建议进入 v0.2.0，重点补强持久化知识库、真实 LangChain provider 冒烟配置、流式回复、后台管理接口权限和 SoloSales 真实端到端联调。
