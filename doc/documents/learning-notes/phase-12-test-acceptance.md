# 阶段 12 学习记录：测试验收与质量门禁

版本：v0.1.0
开发日期：2026-05-28
关联任务：阶段 12 - 测试验收

## 本阶段目标

本阶段不新增业务功能，重点是把首版项目做一次质量门禁：单元测试、代码规范、FastAPI 服务启动、Docker 环境检查和文档一致性检查。

## 本次完成内容

- 使用 `python -m ruff check src tests --fix` 自动修复导入排序、类型注解和部分可安全修复的规范问题。
- 手动拆分运行版代码和测试中的超长行，保持业务逻辑不变。
- 运行 `python -m ruff check src tests`，确认代码规范通过。
- 运行 `python -m pytest -q`，确认全部测试通过。
- 临时启动 FastAPI 服务，并访问 `/health`，确认服务入口可用。
- 安装 Docker CLI 29.5.2?Docker.DockerCLI 29.5.2?，并确认 Docker daemon 仍未运行。
- 实际执行 Docker build，失败点为 Docker daemon 缺失，不是项目 Dockerfile 静态配置失败。

## 验收结果

### 1. 代码规范

```bash
python -m ruff check src tests
```

结果：

```text
All checks passed!
```

### 2. 自动化测试

```bash
python -m pytest -q
```

结果：

```text
53 passed in 0.61s
```

### 3. FastAPI 健康检查

```bash
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001
```

健康检查返回：

```json
{"service":"customer-service-agent","version":"v0.1.0","status":"ok"}
```

### 4. Docker CLI 与 daemon 检查

Docker CLI 已安装：

```text
Docker version 29.5.2, build 79eb04c
```

Docker daemon 未运行，实际 build 失败：

```text
failed to connect to the docker API at npipe:////./pipe/docker_engine; check if the path is correct and if the daemon is running
```

说明：当前只完成了 Docker CLI 安装。要完成 Docker build/run 验收，还需要安装并启动 Docker Desktop，或者配置可访问的远程 Docker Engine。

## Python 知识点

使用 `python -m pytest` 可以明确调用当前 Python 解释器环境中的 pytest，避免系统 PATH 中存在多个 Python 或 pytest 时跑错环境。

代码格式修复不应改变业务逻辑。本阶段修复的是导入顺序、类型注解写法和行宽问题，目标是让项目更容易阅读、审查和自动化检查。

## FastAPI 调试知识点

健康检查接口 `/health` 是服务化项目的最小可用性验证接口。部署平台、Docker Compose、Kubernetes 或宿主站都可以先调用这个接口判断服务是否启动成功。

临时启动 `uvicorn` 做检查时，访问完成后要主动关闭进程，避免端口被长期占用。

## LangChain 项目知识点

本阶段没有新增 LangChain 调用逻辑，但通过全量测试确认多模型工厂、Fake LLM 和 Chat API 编排仍然可用。真实模型调用不应该出现在单元测试里，测试中使用 Fake LLM 可以稳定验证 Agent 编排逻辑。

## 常见错误与排查

### 1. ruff 无法创建缓存文件

如果出现 `Failed to create temporary file ... .ruff_cache`，通常是当前沙箱没有项目目录写权限。解决方式是对项目目录内的 ruff 命令申请权限后重新运行。

### 2. Docker CLI 存在但 build 失败

如果 `docker --version` 能返回版本，但 `docker build` 报 `npipe:////./pipe/docker_engine`，说明 Docker CLI 已安装，但 Docker daemon 没有运行。

排查顺序：

1. 安装 Docker Desktop。
2. 启动 Docker Desktop，等待状态变为 running。
3. 重新打开终端，让 PATH 刷新。
4. 运行 `docker version`，确认 Client 和 Server 都能显示。
5. 再运行项目 Docker build/run 验收。

### 3. 服务启动路径不一致

当前项目实际运行版源码在 `src/customer_service`，所以正确入口是：

```bash
python -m uvicorn src.customer_service.main:app --port 8001
```
