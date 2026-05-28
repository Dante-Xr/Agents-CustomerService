# 阶段 11 学习记录：Docker 打包

版本：v0.1.0
开发日期：2026-05-27
关联任务：阶段 11 - Docker 打包

## 本阶段目标

本阶段为 CustomerService 项目添加 Docker 打包支持。通过 Dockerfile 和 docker-compose 实现容器化部署，确保服务可以在任何支持 Docker 的环境中一致运行。

完成内容：

- 新增 `Dockerfile`。
- 新增 `.dockerignore`。
- 新增 `docker-compose.example.yml`。
- 更新 `README.md` 添加 Docker build、run 和 compose 说明。
- 新增 `tests/test_docker_packaging.py`，验证 Docker 配置静态检查。

## Dockerfile 要点

### 1. 基础镜像

```dockerfile
FROM python:3.11-slim AS runtime
```

使用 `python:3.11-slim` 减小镜像体积，FastAPI 和 LangChain 都可以正常运行。

### 2. 环境变量

```dockerfile
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CUSTOMER_SERVICE_CONFIG_FILE=/app/config.yaml
```

说明：

- `PYTHONDONTWRITEBYTECODE=1`：不生成 `.pyc` 文件。
- `PYTHONUNBUFFERED=1`：日志实时输出，不缓冲。
- `PIP_NO_CACHE_DIR=1`：不缓存 pip 下载，减小镜像体积。
- `CUSTOMER_SERVICE_CONFIG_FILE`：指定配置文件路径。

### 3. 启动命令

```dockerfile
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
```

使用 `0.0.0.0` 确保容器内外都可以访问服务。

## .dockerignore 要点

排除不需要进入镜像的文件：

```
__pycache__
*.pyc
.git
.venv
tests
docs
*.md
.env
.env.*
!.env.example
```

只保留运行必需的代码和配置。

## docker-compose 要点

```yaml
services:
  customer-service:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "8001:8001"
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
    volumes:
      - ./config.yaml:/app/config.yaml:ro
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8001/health"]
      interval: 30s
      timeout: 10s
      retries: 3
```

## Docker 调试命令

构建镜像：

```bash
docker build -t customer-service-agent:v0.1.0 .
```

运行容器：

```bash
docker run -p 8001:8001 \
  -e OPENAI_API_KEY=$OPENAI_API_KEY \
  -v $(pwd)/config.yaml:/app/config.yaml:ro \
  customer-service-agent:v0.1.0
```

使用 docker-compose 启动：

```bash
docker compose -f docker-compose.example.yml up -d
```

查看容器日志：

```bash
docker logs -f <container_id>
```

进入容器调试：

```bash
docker exec -it <container_id> /bin/bash
```

## 常见错误与排查

### 1. Docker daemon 未运行

如果 `docker --version` 能返回版本，但 `docker build` 报 `npipe:////./pipe/docker_engine`，说明 Docker CLI 已安装但 Docker daemon 没有运行。需要启动 Docker Desktop 或配置 Docker Engine。

### 2. 镜像构建失败

检查 Dockerfile 语法和基础镜像是否可访问。国内环境可能需要配置镜像加速。

### 3. 容器无法启动

检查端口是否被占用，配置文件路径是否正确，环境变量是否已设置。
