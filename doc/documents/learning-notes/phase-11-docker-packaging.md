# 阶段 11 学习记录：Docker 打包

- 版本：v0.1.0
- 开发日期：2026-05-27
- 关联任务：阶段 11 - Docker 打包

## 本阶段目标

为 CustomerService 项目加入 Docker 打包支持，让服务可以在支持 Docker 的环境中保持一致运行。

这一阶段的意义是把“本机可以跑”变成“容器里也能稳定跑”，为后续部署和环境一致性打基础。

## 本次完成内容

- 新增 `Dockerfile`。
- 新增 `.dockerignore`。
- 新增 `docker-compose.example.yml`。
- 更新 `README.md` 添加 Docker build、run 和 compose 说明。
- 新增 `tests/test_docker_packaging.py`。

## 涉及文件

- [Dockerfile](D:/coding/codex-project/Agents/CustomerService/Dockerfile)
- [.dockerignore](D:/coding/codex-project/Agents/CustomerService/.dockerignore)
- [docker-compose.example.yml](D:/coding/codex-project/Agents/CustomerService/docker-compose.example.yml)
- [README.md](D:/coding/codex-project/Agents/CustomerService/README.md)
- [tests/test_docker_packaging.py](D:/coding/codex-project/Agents/CustomerService/tests/test_docker_packaging.py)

## Docker 知识点

### 1. 基础镜像

```dockerfile
FROM python:3.11-slim AS runtime
```

使用 `python:3.11-slim` 可以减小镜像体积，同时满足 FastAPI 和 LangChain 的运行要求。

### 2. 环境变量

```dockerfile
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CUSTOMER_SERVICE_CONFIG_FILE=/app/config.yaml
```

这些变量用于减少缓存、改善日志输出并指定配置文件路径。

### 3. 启动命令

```dockerfile
CMD ["uvicorn", "src.customer_service.main:app", "--host", "0.0.0.0", "--port", "8001"]
```

容器内部一般使用 `0.0.0.0` 监听，确保外部可以访问。

## `.dockerignore` 知识点

`.dockerignore` 用于排除不需要进入镜像的文件，例如：

- `__pycache__`
- `*.pyc`
- `.git`
- `.venv`
- `tests`
- `docs`
- `*.md`
- `.env`

这样可以缩小镜像体积。

## `docker-compose` 知识点

compose 文件可以把 API、worker、Redis 等服务一起编排，便于本地验证整体流程。

## 调试命令

```powershell
docker build -t customer-service-agent:v0.1.0 .
docker run -p 8001:8001 -e OPENAI_API_KEY=$OPENAI_API_KEY -v $(pwd)/config.yaml:/app/config.yaml:ro customer-service-agent:v0.1.0
docker compose -f docker-compose.example.yml up -d
docker logs -f <container_id>
```

## 常见错误

### 1. Docker daemon 未运行

如果 `docker --version` 有输出，但 `docker build` 报 `npipe:////./pipe/docker_engine`，说明只有 CLI 安装成功，daemon 没有启动。

### 2. 镜像构建失败

检查 Dockerfile 语法、基础镜像、依赖安装和网络环境。

### 3. 容器无法启动

检查端口占用、配置文件挂载路径、环境变量是否正确。

## 排查思路

先区分问题是出在“构建阶段”还是“运行阶段”，再看是镜像内容、环境变量还是 daemon 状态。

## 验收结果

本阶段完成了 Docker 打包和 compose 示例，为后续容器化部署演练打下了基础。
